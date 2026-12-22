"""Editorial social media card exporters for Loka World.

Renders three publication-grade PNG social cards from a project's structured
verdict (`05f_verdict.json`) and optional quantitative output (`04b_econ_quant.json`):

  - `x_summary`  (1600x900, 16:9): Warm Obsidian editorial summary card for X.
  - `x_twodoors` (1200x900, 4:3):  Warm ivory two-door contrast data card for X.
  - `xhs_cover`  (1200x1600, 3:4): Cinema poster cover with bespoke 3D geometric
                                   SVG backdrop & methodology card for Xiaohongshu.

Design invariants:
  - Strictly ZERO em-dashes (U+2014) anywhere in rendered HTML/text.
  - Zero overflow / zero clipping (`.main-grid` uses `flex: 1; min-height: 0;`).
  - Zero `backdrop-filter` in `xhs_cover` (avoids SwiftShader corner clipping).
  - Fully offline-safe: bespoke inline SVG backdrop, zero external API/CDN calls.
"""

from __future__ import annotations

import html as _html
import json
import os
import re
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .verdict_extractor import CACHE_FILENAME as VERDICT_CACHE_FILENAME
from .verdict_extractor import ensure_v2_verdict
from .publication_view import publication_view

VALID_CARD_TYPES: Tuple[str, str, str] = ("x_summary", "x_twodoors", "xhs_cover")

CARD_DIMENSIONS: Dict[str, Tuple[int, int]] = {
    "x_summary": (1600, 900),
    "x_twodoors": (1200, 900),
    "xhs_cover": (1200, 1600),
}

# Serialize headless Chromium renders so concurrent requests never spike RAM.
_RENDER_SEMAPHORE = threading.Semaphore(1)

_EM_DASH_RE = re.compile(r"\s*[\u2014\u2015]+\s*")
_WHITESPACE_RE = re.compile(r"\s+")


# ---------------------------------------------------------------------------
# Text & Data Helpers
# ---------------------------------------------------------------------------

def _clean_str(val: Any, max_len: int = 0) -> str:
    """Normalize whitespace, strip em-dashes, and optionally truncate cleanly."""
    if val is None:
        return ""
    s = str(val).strip()
    s = re.sub(r"^#{1,6}\s+(?:\d+[.)、]?\s*)?", "", s)
    if not s:
        return ""
    s = _EM_DASH_RE.sub(" · ", s)
    s = _WHITESPACE_RE.sub(" ", s).strip()
    if max_len > 0 and len(s) > max_len:
        cut = s[: max_len - 1].rstrip(" ,;:.·/-")
        if s[max_len - 1].isascii() and s[max_len - 1].isalnum() and " " in cut:
            cut = cut.rsplit(" ", 1)[0]
        s = cut + "…"
    return s


def _esc(val: Any, max_len: int = 0) -> str:
    return _html.escape(_clean_str(val, max_len=max_len), quote=True)


def _norm_lang(lang: Optional[str]) -> str:
    return "en" if str(lang or "").strip().lower() == "en" else "zh"


def _visual_len(s: str) -> float:
    """Approximate display width in Latin-char units (CJK counts as ~1.85)."""
    total = 0.0
    for ch in s:
        total += 1.85 if ord(ch) > 127 else 1.0
    return total


def _tone_class(tone: str, val_str: str = "") -> str:
    t = str(tone or "").strip().lower()
    v = str(val_str or "").strip()
    if t == "neg" or v.startswith("-"):
        return "coral"
    if t in ("pos", "blue") or v.startswith("+"):
        return "sage"
    return "champagne"


def _extract_signed_float(val_str: str) -> Optional[float]:
    m = re.search(r"([+-]?\d[\d,]*(?:\.\d+)?)", str(val_str or "").replace("−", "-"))
    if not m:
        return None
    try:
        return float(m.group(1).replace(",", ""))
    except ValueError:
        return None


def _split_xhs_title(title: str, is_zh: bool) -> Tuple[str, str]:
    """Split headline into 2 balanced poster lines that never overflow."""
    t = _clean_str(title, max_len=28 if is_zh else 54)
    if not t:
        return ("Loka World", "多智能体推演" if is_zh else "Simulation Verdict")

    # Prefer natural punctuation split ONLY when both halves are reasonably balanced
    for sep in ("？", "?", "：", ":", "，", ",", "｜", "|", "·"):
        idx = t.find(sep)
        if 3 <= idx <= len(t) - 3:
            left = t[: idx + (1 if sep in ("？", "?") else 0)].strip(" ·,，:：|｜")
            right = t[idx + 1 :].strip(" ·,，:：|｜")
            if left and right:
                vl, vr = _visual_len(left), _visual_len(right)
                if max(vl, vr) <= (24 if is_zh else 28) and min(vl, vr) >= max(vl, vr) * 0.32:
                    return left, right

    if not is_zh:
        words = t.split(" ")
        if len(words) >= 2:
            best_i = 1
            best_diff = 1e9
            for i in range(1, len(words)):
                l_s = " ".join(words[:i])
                r_s = " ".join(words[i:])
                diff = abs(_visual_len(l_s) - _visual_len(r_s))
                if diff < best_diff:
                    best_diff = diff
                    best_i = i
            return " ".join(words[:best_i]), " ".join(words[best_i:])
        return t, ""

    # CJK balanced split
    if len(t) <= 8:
        return t, ""
    mid = (len(t) + 1) // 2
    return t[:mid], t[mid:]


def _highlight_headline(title: str, stat: str, is_zh: bool) -> str:
    """Wrap the sharpest phrase or headline stat in `<span class="hl">`."""
    t = _clean_str(title, max_len=66 if is_zh else 112)
    st = _clean_str(stat, max_len=20)
    if not t:
        t = "Loka World 多智能体推演裁决" if is_zh else "Loka World Multi-Agent Verdict"

    if st and st.lower() != "verdict" and st in t:
        parts = t.split(st, 1)
        return f'{_html.escape(parts[0])}<span class="hl">{_html.escape(st)}</span>{_html.escape(parts[1])}'

    # Highlight quoted segment if present
    m_q = re.search(r"([「“\"][^」”\"]{2,28}[」”\"])", t)
    if m_q:
        s_idx, e_idx = m_q.span(1)
        return (
            f'{_html.escape(t[:s_idx])}'
            f'<span class="hl">{_html.escape(t[s_idx:e_idx])}</span>'
            f'{_html.escape(t[e_idx:])}'
        )

    # Otherwise highlight the headline stat appended subtly or the second clause
    for sep in ("：", ":", "，", ",", "？", "?"):
        idx = t.find(sep)
        if 4 <= idx <= len(t) - 4:
            return (
                f'{_html.escape(t[: idx + 1])}'
                f'<span class="hl">{_html.escape(t[idx + 1 :])}</span>'
            )

    if st and st.lower() != "verdict":
        return f'{_html.escape(t)} <span class="hl">{_html.escape(st)}</span>'
    return _html.escape(t)


def _resolve_view(verdict: dict, lang: str, quant: Optional[dict]) -> Dict[str, Any]:
    """Extract a unified, localized view from v2 bilingual or legacy verdict JSON."""
    v = verdict if isinstance(verdict, dict) else {}
    norm_lang = _norm_lang(lang)
    is_zh = norm_lang == "zh"

    pack = v.get(norm_lang) if isinstance(v.get(norm_lang), dict) else {}
    alt_pack = v.get("zh" if norm_lang == "en" else "en")
    if not isinstance(alt_pack, dict):
        alt_pack = {}

    def _pick(key: str, default: Any = None) -> Any:
        val = pack.get(key)
        if val not in (None, "", [], {}):
            return val
        val = v.get(key)
        if val not in (None, "", [], {}):
            return val
        val = alt_pack.get(key)
        if val not in (None, "", [], {}):
            return val
        return default

    quant_data: Dict[str, Any] = {}
    if isinstance(quant, dict) and quant:
        quant_data = quant
    elif isinstance(v.get("econ_quant"), dict) and v.get("econ_quant"):
        quant_data = v["econ_quant"]

    title = _clean_str(_pick("title", "Loka World 推演裁决" if is_zh else "Loka World Simulation Verdict"))
    stat = _clean_str(_pick("stat", "0%"))
    tone = str(_pick("tone", "") or "").strip().lower()
    neg = bool(v.get("neg")) if "neg" in v else (tone == "neg" or stat.startswith("-"))
    if not tone:
        tone = "neg" if neg else "blue"

    insight = _clean_str(_pick("insight") or _pick("sub") or "")
    seed = _clean_str(_pick("seed", ""))
    compare = _pick("compare", {})
    if not isinstance(compare, dict):
        compare = {}

    raw_bars = _pick("bars", [])
    bars: List[Dict[str, Any]] = [b for b in raw_bars if isinstance(b, dict)] if isinstance(raw_bars, list) else []

    raw_insts = _pick("insts") or _pick("inst") or []
    insts: List[Dict[str, Any]] = [x for x in raw_insts if isinstance(x, dict)] if isinstance(raw_insts, list) else []

    raw_cohorts = _pick("cohorts", [])
    cohorts: List[Dict[str, Any]] = [x for x in raw_cohorts if isinstance(x, dict)] if isinstance(raw_cohorts, list) else []

    raw_sent = _pick("sent", None)
    if isinstance(raw_sent, list) and len(raw_sent) == 3:
        try:
            s0, s1, s2 = int(round(float(raw_sent[0]))), int(round(float(raw_sent[1]))), int(round(float(raw_sent[2])))
            s_tot = max(1, s0 + s1 + s2)
            bull = int(round(s0 * 100.0 / s_tot))
            neu = int(round(s1 * 100.0 / s_tot))
            bear = max(0, 100 - bull - neu)
            sent = [bull, neu, bear]
        except Exception:
            sent = [30, 25, 45] if neg else [45, 25, 30]
    else:
        sent = [28, 24, 48] if neg else [48, 26, 26]

    report6 = _pick("report6", {})
    if not isinstance(report6, dict):
        report6 = {}

    assump = (report6.get("sec1_summary") or {}).get("assumptions") if isinstance(report6.get("sec1_summary"), dict) else {}
    if not isinstance(assump, dict):
        assump = {}

    agents = 0
    for cand in (v.get("agents"), pack.get("agents")):
        if isinstance(cand, (int, float)) and int(cand) > 0:
            agents = int(cand)
            break
    if agents <= 0:
        agents = 100

    rounds = 0
    for cand in (v.get("rounds"), pack.get("rounds"), quant_data.get("rounds")):
        if isinstance(cand, (int, float)) and int(cand) > 0:
            rounds = int(cand)
            break
    if rounds <= 0:
        rounds = 6

    models_used = quant_data.get("models_used") or v.get("models_used") or []
    if not isinstance(models_used, list):
        models_used = []
    models_clean = [str(m).upper() for m in models_used if str(m).strip()]

    horizon = _clean_str(assump.get("horizon") or v.get("due") or ("12 周" if is_zh else "12 Weeks"), 24)
    due = _clean_str((report6.get("sec6_resolution") or {}).get("due") or v.get("due") or horizon, 24)

    return {
        "lang": norm_lang,
        "is_zh": is_zh,
        "title": title,
        "stat": stat,
        "tone": tone,
        "neg": neg,
        "insight": insight,
        "seed": seed,
        "compare": compare,
        "bars": bars,
        "insts": insts,
        "cohorts": cohorts,
        "sent": sent,
        "report6": report6,
        "assumptions": assump,
        "agents": agents,
        "rounds": rounds,
        "models": models_clean,
        "horizon": horizon,
        "due": due,
        "quant": quant_data,
    }


def _build_summary_rows(ctx: Dict[str, Any]) -> List[Dict[str, str]]:
    """Build 3 to 4 editorial ledger rows (name, sub, val, badge, cls)."""
    is_zh = ctx["is_zh"]
    bars = ctx["bars"]
    insts = ctx["insts"]
    cohorts = ctx["cohorts"]
    quant = ctx["quant"]
    plan_comp = quant.get("plan_comparison") if isinstance(quant.get("plan_comparison"), list) else []

    rows: List[Dict[str, str]] = []

    # If multi-plan Monte Carlo comparison is available, lead with those options
    if len(plan_comp) >= 2:
        for idx, p in enumerate(plan_comp[:4]):
            if not isinstance(p, dict):
                continue
            name = _clean_str(p.get("label") or p.get("name") or f"Plan {idx + 1}", 34)
            wr = p.get("win_rate")
            med = p.get("median_outcome")
            p10 = p.get("p10")
            val_s = f"{float(wr):.1f}%" if isinstance(wr, (int, float)) else ctx["stat"]
            med_s = f"{float(med):+.1f}%" if isinstance(med, (int, float)) else "-"
            sub_s = (
                f"中位结果 {med_s} · P10 下限 {float(p10):+.1f}%"
                if (is_zh and isinstance(p10, (int, float)))
                else (
                    f"Median {med_s} · P10 floor {float(p10):+.1f}%"
                    if isinstance(p10, (int, float))
                    else ("蒙特卡洛 1,000 次实跑" if is_zh else "1,000 Monte Carlo trials")
                )
            )
            cls = "sage" if idx == 0 else ("champagne" if idx == 1 else "coral")
            rows.append({
                "name": name,
                "sub": _clean_str(sub_s, 54),
                "val": val_s,
                "aux": med_s,
                "cls": cls,
            })

    if len(rows) < 3:
        actors = cohorts + insts
        for idx, b in enumerate(bars[:4]):
            if len(rows) >= 4:
                break
            lbl = _clean_str(b.get("label") or f"Metric {idx + 1}", 34)
            val = _clean_str(b.get("val") or "0%", 18)
            pct = int(b.get("pct") or 50)
            cls = _tone_class(b.get("tone", ""), val)
            sub_txt = ""
            if idx < len(actors):
                actor = actors[idx]
                a_name = _clean_str(actor.get("name") or "", 24)
                a_desc = _clean_str(actor.get("d") or actor.get("detail") or actor.get("w") or actor.get("tag") or "", 36)
                sub_txt = f"{a_name} · {a_desc}" if (a_name and a_desc) else (a_name or a_desc)
            if not sub_txt:
                if cls == "coral":
                    sub_txt = "下行承压与结构摩擦项" if is_zh else "Downside pressure and structural drag"
                elif cls == "sage":
                    sub_txt = "相对占优或正向缓冲项" if is_zh else "Relative upside or resilient buffer"
                else:
                    sub_txt = "中性均衡观测项" if is_zh else "Equilibrium reference indicator"
            rows.append({
                "name": lbl,
                "sub": _clean_str(sub_txt, 54),
                "val": val,
                "aux": f"{pct}%",
                "cls": cls,
            })

    # Pad to at least 3 rows from actors/sentiment if sparse
    if len(rows) < 3:
        for actor in (insts + cohorts):
            if len(rows) >= 3:
                break
            rows.append({
                "name": _clean_str(actor.get("name") or ("核心主体" if is_zh else "Core Actor"), 34),
                "sub": _clean_str(actor.get("d") or actor.get("detail") or "", 54),
                "val": _clean_str(actor.get("w") or actor.get("tag") or "Core", 18),
                "aux": ctx["horizon"],
                "cls": "champagne",
            })

    while len(rows) < 3:
        idx = len(rows)
        rows.append({
            "name": (f"结构因子 {idx + 1}" if is_zh else f"Structural Factor {idx + 1}"),
            "sub": ("多智能体演化均衡观测" if is_zh else "Multi-agent equilibrium observation"),
            "val": ctx["stat"],
            "aux": f"{ctx['rounds']}R",
            "cls": "champagne",
        })

    return rows[:4]


def _build_summary_stat_cards(ctx: Dict[str, Any]) -> List[Dict[str, str]]:
    """Build exactly 4 right-panel friction / quantitative solver stat cards."""
    is_zh = ctx["is_zh"]
    quant = ctx["quant"]
    io_res = quant.get("io") if isinstance(quant.get("io"), dict) else {}
    cge_res = quant.get("cge") if isinstance(quant.get("cge"), dict) else {}
    mc_res = quant.get("mc") if isinstance(quant.get("mc"), dict) else {}
    r6 = ctx["report6"]
    sec3 = r6.get("sec3_causal") if isinstance(r6.get("sec3_causal"), dict) else {}
    sec5 = r6.get("sec5_sensitivity") if isinstance(r6.get("sec5_sensitivity"), dict) else {}
    sens_pts = sec5.get("points") if isinstance(sec5.get("points"), list) else []
    bars = ctx["bars"]
    sent = ctx["sent"]

    cards: List[Dict[str, str]] = []

    # Card 1: Headline Equilibrium Verdict
    metric_name = _clean_str(ctx["assumptions"].get("metric") or "", 36)
    cards.append({
        "lbl": ("核心均衡裁决" if is_zh else "Headline Verdict"),
        "big": _clean_str(ctx["stat"], 14),
        "sub": _clean_str(
            metric_name or (f"{ctx['agents']} 智能体 × {ctx['rounds']} 轮收敛落点" if is_zh else f"Converged across {ctx['agents']} agents and {ctx['rounds']} rounds"),
            66,
        ),
        "cls": "coral" if ctx["neg"] else "sage",
    })

    # Card 2: IO Leontief multiplier / CGE price shift / MC breach prob
    if io_res and isinstance(io_res.get("leontief_multiplier"), (int, float)):
        mult = float(io_res["leontief_multiplier"])
        sharp = io_res.get("sharpest_spillover") if isinstance(io_res.get("sharpest_spillover"), dict) else {}
        s_sec = _clean_str(sharp.get("sector") or "", 24)
        s_tot = _clean_str(sharp.get("formatted_total") or "", 14)
        sub2 = (
            f"二阶最大溢出: {s_sec} ({s_tot})" if (is_zh and s_sec)
            else (f"Peak spillover: {s_sec} ({s_tot})" if s_sec else ("列昂惕夫投入产出传导乘数" if is_zh else "Leontief input-output spillover multiplier"))
        )
        cards.append({
            "lbl": ("IO 溢出传导乘数" if is_zh else "IO Leontief Multiplier"),
            "big": f"{mult:.2f}×",
            "sub": _clean_str(sub2, 66),
            "cls": "champagne",
        })
    elif mc_res and isinstance(mc_res.get("breach_prob_pct"), (int, float)):
        bp = float(mc_res["breach_prob_pct"])
        cards.append({
            "lbl": ("尾部突破概率" if is_zh else "Tail Breach Probability"),
            "big": f"{bp:.1f}%",
            "sub": _clean_str(
                f"1,000 次蒙特卡洛抽样 P10={float(mc_res.get('p10', 0)):+.1f}% / P90={float(mc_res.get('p90', 0)):+.1f}%"
                if is_zh else f"1,000 MC trials spanning P10 {float(mc_res.get('p10', 0)):+.1f}% to P90 {float(mc_res.get('p90', 0)):+.1f}%",
                66,
            ),
            "cls": "coral" if bp >= 40 else "champagne",
        })
    elif len(bars) >= 2:
        b1 = bars[1]
        cards.append({
            "lbl": _clean_str(b1.get("label") or ("次级压力指标" if is_zh else "Secondary Signal"), 28),
            "big": _clean_str(b1.get("val") or ctx["stat"], 14),
            "sub": _clean_str("二阶传导关键分项指标" if is_zh else "Key second-order divergence metric", 66),
            "cls": _tone_class(b1.get("tone", ""), str(b1.get("val") or "")),
        })
    else:
        cards.append({
            "lbl": ("看空压力占比" if is_zh else "Bearish Pressure Share"),
            "big": f"{sent[2]}%",
            "sub": _clean_str(
                f"多空立场分布: 看多 {sent[0]}% · 中性 {sent[1]}% · 看空 {sent[2]}%"
                if is_zh else f"Agent stance split: {sent[0]}% bull · {sent[1]}% neutral · {sent[2]}% bear",
                66,
            ),
            "cls": "coral",
        })

    # Card 3: CGE equilibrium shift OR MC tail/win OR Causal Peak step
    if cge_res and isinstance(cge_res.get("headline_price_shift_pct"), (int, float)):
        ps = float(cge_res["headline_price_shift_pct"])
        iters = int(cge_res.get("iterations") or 12)
        cards.append({
            "lbl": ("CGE 均衡价格偏移" if is_zh else "CGE Equilibrium Shift"),
            "big": f"{ps:+.1f}%",
            "sub": _clean_str(
                f"瓦尔拉斯均衡 {iters} 轮迭代出清后的价格/利润偏移"
                if is_zh else f"Walrasian price/margin clearing after {iters} iterations",
                66,
            ),
            "cls": "coral" if ps < 0 else "sage",
        })
    elif mc_res and isinstance(mc_res.get("breach_prob_pct"), (int, float)) and not any("MC" in c["lbl"] or "尾部" in c["lbl"] for c in cards):
        bp = float(mc_res["breach_prob_pct"])
        cards.append({
            "lbl": ("风险穿透概率" if is_zh else "Downside Breach Risk"),
            "big": f"{bp:.1f}%",
            "sub": _clean_str(
                f"蒙特卡洛 {int(mc_res.get('trials') or 1000):,} 次随机扰动中击穿阈值占比"
                if is_zh else f"Share of {int(mc_res.get('trials') or 1000):,} Monte Carlo paths breaching threshold",
                66,
            ),
            "cls": "coral" if bp >= 35 else "champagne",
        })
    else:
        steps = sec3.get("steps") if isinstance(sec3.get("steps"), list) else []
        peak_step = next((s for s in steps if isinstance(s, dict) and s.get("cls") == "peak"), None)
        if peak_step:
            pk_title = _clean_str(peak_step.get("title") or ("二阶拐点" if is_zh else "Inflection Peak"), 26)
            pk_desc = _clean_str(peak_step.get("desc") or "", 66)
            m_r = re.search(r"R(\d+)", pk_title + " " + pk_desc)
            big3 = f"R{m_r.group(1)}" if m_r else f"R{max(2, ctx['rounds'] // 2)}"
            cards.append({
                "lbl": ("二阶溢出拐点" if is_zh else "Causal Inflection Peak"),
                "big": big3,
                "sub": pk_desc or pk_title,
                "cls": "champagne",
            })
        else:
            cards.append({
                "lbl": ("多空情绪极化" if is_zh else "Bearish Sentiment Share"),
                "big": f"{sent[2]}%",
                "sub": _clean_str(
                    f"看多 {sent[0]}% vs 中性 {sent[1]}% vs 看空 {sent[2]}%"
                    if is_zh else f"Bull {sent[0]}% vs Neutral {sent[1]}% vs Bear {sent[2]}%",
                    66,
                ),
                "cls": "coral" if sent[2] >= sent[0] else "sage",
            })

    # Card 4: Sensitivity 50% or 100% Buffer OR 3rd bar / Sentiment
    if len(sens_pts) >= 3 and isinstance(sens_pts[-1], dict):
        p0 = _clean_str(sens_pts[0].get("val") or ctx["stat"], 14)
        p50 = _clean_str(sens_pts[len(sens_pts) // 2].get("val") or ctx["stat"], 14)
        p100 = _clean_str(sens_pts[-1].get("val") or ctx["stat"], 14)
        cards.append({
            "lbl": ("50% 缓冲收敛值" if is_zh else "50% Buffer Outcome"),
            "big": p50,
            "sub": _clean_str(
                f"无缓冲 {p0} 至 100% 满额干预 {p100}"
                if is_zh else f"Spans {p0} (0% buffer) to {p100} (100% buffer)",
                66,
            ),
            "cls": "sage",
        })
    elif len(bars) >= 3:
        b2 = bars[2]
        cards.append({
            "lbl": _clean_str(b2.get("label") or ("关键缓冲指标" if is_zh else "Key Metric"), 28),
            "big": _clean_str(b2.get("val") or ctx["stat"], 14),
            "sub": _clean_str("多主体博弈后的稳态量化结果" if is_zh else "Steady-state output across modeled actors", 66),
            "cls": _tone_class(b2.get("tone", ""), str(b2.get("val") or "")),
        })
    else:
        cards.append({
            "lbl": ("模拟推演规模" if is_zh else "Simulation Scale"),
            "big": f"{ctx['agents']}×{ctx['rounds']}",
            "sub": _clean_str(
                f"{ctx['agents']} 位异质智能体 · {ctx['rounds']} 轮动态互动"
                if is_zh else f"{ctx['agents']} heterogeneous agents across {ctx['rounds']} rounds",
                66,
            ),
            "cls": "sage",
        })

    return cards[:4]


def _pick_flip_threshold(ctx: Dict[str, Any]) -> str:
    """Return a sharp, single-paragraph flip threshold text (zero em-dashes)."""
    is_zh = ctx["is_zh"]
    r6 = ctx["report6"]
    sec5 = r6.get("sec5_sensitivity") if isinstance(r6.get("sec5_sensitivity"), dict) else {}
    lead = _clean_str(sec5.get("lead") or "", 170)
    pts = sec5.get("points") if isinstance(sec5.get("points"), list) else []

    if lead and len(lead) >= 18:
        return lead
    if len(pts) >= 3 and isinstance(pts[0], dict) and isinstance(pts[-1], dict):
        v0 = _clean_str(pts[0].get("val") or ctx["stat"])
        v50 = _clean_str(pts[len(pts) // 2].get("val") or ctx["stat"])
        v100 = _clean_str(pts[-1].get("val") or ctx["stat"])
        if is_zh:
            return f"0% 无缓冲落点 {v0}，50% 缓冲可收敛至 {v50}，100% 满额干预后均衡移至 {v100}。"
        return f"Unbuffered equilibrium lands at {v0}; a 50% buffer narrows it to {v50}, and 100% intervention shifts it to {v100}."
    if ctx["insight"]:
        return _clean_str(ctx["insight"], 170)
    if is_zh:
        return f"核心指标在 {ctx['rounds']} 轮博弈后收敛于 {ctx['stat']}，需重点观测二阶溢出与临界缓冲阈值。"
    return f"Primary equilibrium settles at {ctx['stat']} after {ctx['rounds']} rounds; monitor second-order spillover thresholds."


# ---------------------------------------------------------------------------
# Card 1: X 16:9 Editorial Summary Card (1600x900)
# ---------------------------------------------------------------------------

def _render_x_summary(ctx: Dict[str, Any]) -> str:
    is_zh = ctx["is_zh"]
    w, h = CARD_DIMENSIONS["x_summary"]
    rows = _build_summary_rows(ctx)
    stat_cards = _build_summary_stat_cards(ctx)
    flip_text = _pick_flip_threshold(ctx)
    sent = ctx["sent"]
    cmp_obj = ctx["compare"]

    models_str = " + ".join(ctx["models"]) if ctx["models"] else ("多智能体沙盘" if is_zh else "Multi-Agent Sandbox")
    kicker = (
        f"LOKA WORLD · {ctx['horizon']} · {models_str}"
        if is_zh
        else f"LOKA WORLD · {ctx['horizon']} · {models_str}"
    )

    h1_html = _highlight_headline(ctx["title"], ctx["stat"], is_zh)
    vlen = _visual_len(ctx["title"])
    h1_size = 42 if vlen <= 56 else (37 if vlen <= 76 else 33)

    serif_font = (
        '"Songti SC", "STSong", "Noto Serif CJK SC", "Source Han Serif SC", "SimSun", Georgia, serif'
        if is_zh
        else 'Georgia, "Times New Roman", "Noto Serif", serif'
    )
    sans_font = (
        '-apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC", "Microsoft YaHei", sans-serif'
        if is_zh
        else '-apple-system, BlinkMacSystemFont, "Inter", "Helvetica Neue", "Segoe UI", sans-serif'
    )

    # Left panel table rows
    row_html_parts: List[str] = []
    for idx, r in enumerate(rows):
        border_style = ' style="border-bottom:none;"' if idx == len(rows) - 1 else ""
        row_html_parts.append(
            f"""          <div class="row"{border_style}>
            <div class="cell-main">
              <div class="name {r['cls']}">{_esc(r['name'], 34)}</div>
              <div class="sub">{_esc(r['sub'], 54)}</div>
            </div>
            <div class="num {r['cls']}">{_esc(r['val'], 16)}</div>
            <div class="num num-sm {r['cls']}">{_esc(r['aux'], 14)}</div>
          </div>"""
        )
    rows_html = "\n".join(row_html_parts)

    # Stacked comparison bars in left panel split-box
    split_bars_html_parts: List[str] = []
    cmp_left = _clean_str(cmp_obj.get("left") or "", 34)
    cmp_right = _clean_str(cmp_obj.get("right") or "", 34)
    if cmp_left and cmp_right:
        try:
            cmp_pct = max(15, min(85, int(round(float(cmp_obj.get("pct") or 55)))))
        except Exception:
            cmp_pct = 55
        rem_pct = 100 - cmp_pct
        left_cls = "coral" if ctx["neg"] else "sage"
        right_cls = "sage" if ctx["neg"] else "champagne"
        seg1_cls = "seg-a" if ctx["neg"] else "seg-b"
        seg2_cls = "seg-b" if ctx["neg"] else "seg-c"
        split_bars_html_parts.append(
            f"""        <div>
          <div class="split-lbl">
            <span>{_esc('核心路径对照' if is_zh else 'Primary Path Balance')}</span>
            <span><span class="{left_cls}">{_esc(cmp_left)}</span> · <span class="{right_cls}">{_esc(cmp_right)}</span></span>
          </div>
          <div class="bar">
            <div class="{seg1_cls}" style="width:{cmp_pct}%;"></div>
            <div class="{seg2_cls}" style="width:{rem_pct}%;"></div>
          </div>
        </div>"""
        )

    bull_lbl = f"看多 {sent[0]}%" if is_zh else f"Bull {sent[0]}%"
    neu_lbl = f"中性 {sent[1]}%" if is_zh else f"Neutral {sent[1]}%"
    bear_lbl = f"看空 {sent[2]}%" if is_zh else f"Bear {sent[2]}%"
    split_bars_html_parts.append(
        f"""        <div>
          <div class="split-lbl">
            <span>{_esc('多智能体最终立场分布' if is_zh else 'Final Agent Sentiment Split')}</span>
            <span><span class="sage">{_esc(bull_lbl)}</span> · <span class="champagne">{_esc(neu_lbl)}</span> · <span class="coral">{_esc(bear_lbl)}</span></span>
          </div>
          <div class="bar">
            <div class="seg-b" style="width:{sent[0]}%;"></div>
            <div class="seg-c" style="width:{sent[1]}%;"></div>
            <div class="seg-a" style="width:{sent[2]}%;"></div>
          </div>
        </div>"""
    )
    split_bars_html = "\n".join(split_bars_html_parts)

    # Right panel 2x2 stat cards
    stat_html_parts: List[str] = []
    for c in stat_cards:
        big_len = len(c["big"])
        big_sz = 46 if big_len <= 6 else (38 if big_len <= 9 else 32)
        stat_html_parts.append(
            f"""        <div class="stat-card">
          <div class="st-lbl">{_esc(c['lbl'], 28)}</div>
          <div class="st-big {c['cls']}" style="font-size:{big_sz}px;">{_esc(c['big'], 14)}</div>
          <div class="st-sub">{_esc(c['sub'], 68)}</div>
        </div>"""
        )
    stat_cards_html = "\n".join(stat_html_parts)

    tbl_title = (
        f"核心推演结果 · {ctx['agents']} 位智能体 × {ctx['rounds']} 轮实跑"
        if is_zh
        else f"Modeled Outcomes · {ctx['agents']} Agents × {ctx['rounds']} Rounds"
    )
    col_h1 = "实体 / 指标维度" if is_zh else "Entity / Indicator"
    col_h2 = "核心数值" if is_zh else "Modeled Value"
    col_h3 = "权重 / 强度" if is_zh else "Weight / Index"
    split_title = "博弈对照与情绪分布" if is_zh else "Balance & Agent Sentiment Split"
    right_title = "核心摩擦与量化求解信号" if is_zh else "Core Friction & Quantitative Signals"
    flip_tag = "FLIP THRESHOLD"
    footer_left = (
        f"Loka World · {ctx['agents']} 位智能体 · {ctx['rounds']} 轮实跑 · {models_str}"
        if is_zh
        else f"Loka World · {ctx['agents']} Agents · {ctx['rounds']} Rounds · {models_str}"
    )

    return f"""<!DOCTYPE html>
<html lang="{'zh-CN' if is_zh else 'en'}">
<head>
<meta charset="UTF-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {w}px; height: {h}px; overflow: hidden;
    background: #0E0E0D;
    color: #F7F5F0;
    font-family: {sans_font};
  }}
  .canvas {{
    position: relative; width: {w}px; height: {h}px;
    padding: 38px 58px 28px 58px;
    display: flex; flex-direction: column; justify-content: space-between;
    background:
      radial-gradient(circle at 86% 12%, rgba(228,198,135,0.11), transparent 44%),
      radial-gradient(circle at 12% 88%, rgba(125,211,176,0.09), transparent 44%),
      #0E0E0D;
  }}
  .top-rule {{
    position: absolute; top: 0; left: 0; right: 0; height: 4px;
    background: linear-gradient(90deg, #E4C687 0%, #7DD3B0 55%, #E88B84 100%);
  }}
  .kicker {{
    font-family: "SF Mono", Menlo, Consolas, monospace; font-size: 14px; font-weight: 700;
    letter-spacing: 2px; color: #E4C687; text-transform: uppercase; margin-bottom: 10px;
  }}
  h1 {{
    font-family: {serif_font};
    font-size: {h1_size}px; font-weight: 700; line-height: 1.18; color: #F7F5F0;
    max-width: 1480px; letter-spacing: -0.3px;
    display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
  }}
  h1 .hl {{ color: #E4C687; }}
  .main-grid {{
    display: grid; grid-template-columns: 1.28fr 0.92fr; gap: 26px;
    margin-top: 20px; align-items: stretch; flex: 1; min-height: 0;
  }}
  .panel {{
    background: rgba(255,255,255,0.026);
    border: 1px solid rgba(247,245,240,0.12);
    border-radius: 18px; padding: 22px 26px;
    display: flex; flex-direction: column; justify-content: space-between;
    overflow: hidden; min-height: 0;
  }}
  .panel-title {{
    font-family: "SF Mono", Menlo, Consolas, monospace; font-size: 13px; font-weight: 700;
    letter-spacing: 1.4px; color: rgba(247,245,240,0.58); text-transform: uppercase;
    margin-bottom: 10px;
  }}
  .rows {{ display: flex; flex-direction: column; border-top: 1px solid rgba(247,245,240,0.12); }}
  .row {{
    display: grid; grid-template-columns: 1.95fr 0.68fr 0.56fr;
    align-items: center; gap: 12px;
    padding: 13px 0; border-bottom: 1px solid rgba(247,245,240,0.12);
  }}
  .row-head {{
    padding: 8px 0; font-size: 12px; letter-spacing: 0.9px; text-transform: uppercase;
    color: rgba(247,245,240,0.48); font-family: "SF Mono", Menlo, Consolas, monospace;
  }}
  .cell-main {{ min-width: 0; }}
  .name {{
    font-family: {serif_font}; font-size: 20px; font-weight: 700;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }}
  .sub {{
    font-size: 13.5px; color: rgba(247,245,240,0.58); margin-top: 4px;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }}
  .num {{
    font-family: {serif_font}; font-size: 27px; font-weight: 700;
    text-align: right; white-space: nowrap;
  }}
  .num-sm {{ font-size: 21px; opacity: 0.88; }}
  .sage {{ color: #7DD3B0; }} .champagne {{ color: #E4C687; }} .coral {{ color: #E88B84; }}

  .split-box {{
    margin-top: 12px; padding-top: 12px;
    border-top: 1px solid rgba(247,245,240,0.12);
    display: flex; flex-direction: column; gap: 11px;
  }}
  .split-lbl {{
    display: flex; justify-content: space-between; align-items: center; gap: 12px;
    font-size: 13.5px; color: rgba(247,245,240,0.82); font-weight: 600; margin-bottom: 6px;
    white-space: nowrap; overflow: hidden;
  }}
  .bar {{
    height: 12px; border-radius: 99px; overflow: hidden; display: flex;
    background: rgba(247,245,240,0.08);
  }}
  .seg-b {{ background: #7DD3B0; }}
  .seg-c {{ background: #E4C687; }}
  .seg-a {{ background: #E88B84; }}

  .stat-grid {{
    display: grid; grid-template-columns: 1fr 1fr; grid-template-rows: 1fr 1fr;
    gap: 15px; flex: 1; min-height: 0;
  }}
  .stat-card {{
    background: rgba(247,245,240,0.032);
    border: 1px solid rgba(247,245,240,0.11);
    border-radius: 14px; padding: 16px 18px;
    display: flex; flex-direction: column; justify-content: space-between;
    overflow: hidden; min-height: 0;
  }}
  .st-lbl {{
    font-size: 14.5px; font-weight: 600; color: rgba(247,245,240,0.74);
    line-height: 1.25; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }}
  .st-big {{
    font-family: {serif_font}; font-size: 46px; font-weight: 700;
    line-height: 1.04; letter-spacing: -0.8px; margin: 6px 0 4px 0;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }}
  .st-sub {{
    font-size: 13.5px; color: rgba(247,245,240,0.58); line-height: 1.32;
    display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
  }}

  .flip-bar {{
    margin-top: 16px;
    padding: 14px 22px; border-radius: 14px;
    background: rgba(228,198,135,0.08);
    border: 1px solid rgba(228,198,135,0.36);
    display: flex; align-items: center; gap: 16px;
  }}
  .flip-tag {{
    font-family: "SF Mono", Menlo, Consolas, monospace; font-size: 12.5px; font-weight: 700;
    letter-spacing: 1.5px; color: #0E0E0D; background: #E4C687;
    padding: 5px 11px; border-radius: 6px; white-space: nowrap; flex-shrink: 0;
  }}
  .flip-txt {{
    font-size: 16px; color: #F7F5F0; font-weight: 500; line-height: 1.35;
    display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
  }}

  .footer {{
    margin-top: 12px; display: flex; justify-content: space-between; align-items: center;
    font-family: "SF Mono", Menlo, Consolas, monospace; font-size: 13px;
    color: rgba(247,245,240,0.50); letter-spacing: 0.4px;
  }}
  .footer-site {{ color: rgba(228,198,135,0.86); font-weight: 600; }}
</style>
</head>
<body>
<div class="canvas">
  <div class="top-rule"></div>
  <div>
    <div class="kicker">{_esc(kicker, 88)}</div>
    <h1>{h1_html}</h1>
  </div>

  <div class="main-grid">
    <div class="panel">
      <div>
        <div class="panel-title">{_esc(tbl_title, 76)}</div>
        <div class="rows">
          <div class="row row-head">
            <div>{_esc(col_h1)}</div>
            <div style="text-align:right;">{_esc(col_h2)}</div>
            <div style="text-align:right;">{_esc(col_h3)}</div>
          </div>
{rows_html}
        </div>
      </div>

      <div class="split-box">
        <div class="panel-title" style="margin-bottom:2px;">{_esc(split_title)}</div>
{split_bars_html}
      </div>
    </div>

    <div class="panel">
      <div class="panel-title">{_esc(right_title)}</div>
      <div class="stat-grid">
{stat_cards_html}
      </div>
    </div>
  </div>

  <div class="flip-bar">
    <div class="flip-tag">{_esc(flip_tag)}</div>
    <div class="flip-txt">{_esc(flip_text, 170)}</div>
  </div>

  <div class="footer">
    <div>{_esc(footer_left, 110)}</div>
    <div class="footer-site">world.loka.global</div>
  </div>
</div>
</body>
</html>"""


# ---------------------------------------------------------------------------
# Card 2: X 4:3 White Two-Door Data Meme (1200x900)
# ---------------------------------------------------------------------------

def _build_twodoors_sides(ctx: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any], str]:
    """Assemble Left Door (Risk/Bearish), Right Door (Winning/Resilient), and Bottom 3rd Bar."""
    is_zh = ctx["is_zh"]
    bars = ctx["bars"]
    cohorts = ctx["cohorts"]
    insts = ctx["insts"]
    quant = ctx["quant"]
    r6 = ctx["report6"]
    sent = ctx["sent"]
    sec5 = r6.get("sec5_sensitivity") if isinstance(r6.get("sec5_sensitivity"), dict) else {}
    sens_pts = sec5.get("points") if isinstance(sec5.get("points"), list) else []
    plan_comp = quant.get("plan_comparison") if isinstance(quant.get("plan_comparison"), list) else []
    io_res = quant.get("io") if isinstance(quant.get("io"), dict) else {}
    cge_res = quant.get("cge") if isinstance(quant.get("cge"), dict) else {}
    mc_res = quant.get("mc") if isinstance(quant.get("mc"), dict) else {}

    neg_bars = [b for b in bars if _tone_class(b.get("tone", ""), str(b.get("val") or "")) == "coral"]
    pos_bars = [b for b in bars if _tone_class(b.get("tone", ""), str(b.get("val") or "")) == "sage"]

    # Case A: Multi-plan comparison (e.g., Strategy A vs Strategy B + optional Strategy C)
    if len(plan_comp) >= 2:
        win_p = plan_comp[0]
        lose_p = plan_comp[-1]
        left_big = f"{float(lose_p.get('win_rate', 0)):.1f}%"
        right_big = f"{float(win_p.get('win_rate', 0)):.1f}%"
        left_door = {
            "kicker": "选择 1 · 承压落败路径" if is_zh else "DOOR 1 · HIGH FRICTION",
            "title": _clean_str(lose_p.get("label") or ("高风险路径" if is_zh else "Underperforming Path"), 30),
            "big": left_big,
            "big_lbl": "1,000 次蒙特卡洛胜率占比" if is_zh else "win share across 1,000 MC trials",
            "facts": [
                (
                    f"中位净结果: {float(lose_p.get('median_outcome', 0)):+.1f}% (P10: {float(lose_p.get('p10', 0)):+.1f}%)"
                    if is_zh else f"Median outcome: {float(lose_p.get('median_outcome', 0)):+.1f}% (P10: {float(lose_p.get('p10', 0)):+.1f}%)"
                ),
                (
                    f"风险穿透概率: {float(mc_res.get('breach_prob_pct', 0)):.1f}% · 波动摩擦显著"
                    if is_zh else f"Tail breach risk: {float(mc_res.get('breach_prob_pct', 0)):.1f}% under friction"
                ),
                (
                    f"智能体看空比例: {sent[2]}% · 周期 {ctx['horizon']}"
                    if is_zh else f"Bearish agent share: {sent[2]}% over {ctx['horizon']}"
                ),
            ],
            "pill": (
                f"综合排位落后 · 胜率差距 {abs(float(win_p.get('win_rate', 0)) - float(lose_p.get('win_rate', 0))):.1f}pp"
                if is_zh else f"Trails winner by {abs(float(win_p.get('win_rate', 0)) - float(lose_p.get('win_rate', 0))):.1f}pp win share"
            ),
        }
        right_door = {
            "kicker": "选择 2 · 胜出占优路径" if is_zh else "DOOR 2 · WINNING PATH",
            "title": _clean_str(win_p.get("label") or ("稳健占优路径" if is_zh else "Leading Strategy"), 30),
            "big": right_big,
            "big_lbl": "1,000 次蒙特卡洛胜出第一" if is_zh else "overall win share (#1 across trials)",
            "facts": [
                (
                    f"中位净结果: {float(win_p.get('median_outcome', 0)):+.1f}% (P90: {float(win_p.get('p90', 0)):+.1f}%)"
                    if is_zh else f"Median outcome: {float(win_p.get('median_outcome', 0)):+.1f}% (P90: {float(win_p.get('p90', 0)):+.1f}%)"
                ),
                (
                    f"下行护城河 P10: {float(win_p.get('p10', 0)):+.1f}% · 抗冲击更稳"
                    if is_zh else f"Downside floor P10: {float(win_p.get('p10', 0)):+.1f}% resilience"
                ),
                (
                    f"智能体看多比例: {sent[0]}% · 经 {ctx['rounds']} 轮验证"
                    if is_zh else f"Bullish agent share: {sent[0]}% across {ctx['rounds']} rounds"
                ),
            ],
            "pill": (
                f"首选胜出路径 · 领先优势明显"
                if is_zh else f"#1 Ranked Path · Clear Edge in {ctx['rounds']} Rounds"
            ),
        }
        if len(plan_comp) >= 3:
            mid_p = plan_comp[1]
            third_bar = (
                f"第 3 路径 ({_clean_str(mid_p.get('label'), 24)}): 胜率 {float(mid_p.get('win_rate', 0)):.1f}%，"
                f"中位结果 {float(mid_p.get('median_outcome', 0)):+.1f}%，P10 下限 {float(mid_p.get('p10', 0)):+.1f}%。"
                if is_zh
                else f"Door 3 ({_clean_str(mid_p.get('label'), 28)}): {float(mid_p.get('win_rate', 0)):.1f}% win share, "
                f"{float(mid_p.get('median_outcome', 0)):+.1f}% median, {float(mid_p.get('p10', 0)):+.1f}% P10 floor across {ctx['rounds']} rounds."
            )
        else:
            third_bar = _pick_flip_threshold(ctx)
        return left_door, right_door, third_bar

    # Case B: General World / Structural Shock Simulation (Risk/Shock Side vs Resilient/Buffered Side)
    left_bar = neg_bars[0] if neg_bars else (bars[0] if bars else {"label": "核心冲击" if is_zh else "Primary Shock", "val": ctx["stat"], "pct": 65})
    right_bar = (
        pos_bars[0]
        if pos_bars
        else (
            {"label": ("满额缓冲均衡" if is_zh else "Buffered Equilibrium"), "val": str(sens_pts[-1].get("val") or ctx["stat"]), "pct": 45}
            if len(sens_pts) >= 3 and isinstance(sens_pts[-1], dict)
            else (bars[1] if len(bars) > 1 else {"label": ("稳健对冲端" if is_zh else "Resilient Counterweight"), "val": f"{sent[0]}%", "pct": sent[0]})
        )
    )

    left_actor = cohorts[0] if cohorts else (insts[0] if insts else {})
    right_actor = insts[0] if (insts and insts[0] is not left_actor) else (cohorts[1] if len(cohorts) > 1 else {})
    third_actor = cohorts[2] if len(cohorts) > 2 else (cohorts[1] if len(cohorts) > 1 else (insts[1] if len(insts) > 1 else {}))

    sharp = io_res.get("sharpest_spillover") if isinstance(io_res.get("sharpest_spillover"), dict) else {}
    left_facts = [
        _clean_str(
            f"受压群体: {left_actor.get('name', '')} ({left_actor.get('w', '')})"
            if (is_zh and left_actor.get("name"))
            else (
                f"Exposed group: {left_actor.get('name', '')}"
                if left_actor.get("name")
                else (f"核心冲击指标落点: {ctx['stat']}" if is_zh else f"Primary equilibrium settles at {ctx['stat']}")
            ),
            48,
        ),
        _clean_str(
            f"二阶最大溢出: {sharp.get('sector')} ({sharp.get('formatted_total')})"
            if (is_zh and sharp.get("sector"))
            else (
                f"Peak spillover: {sharp.get('sector')} ({sharp.get('formatted_total')})"
                if sharp.get("sector")
                else (
                    f"CGE 价格偏移: {float(cge_res['headline_price_shift_pct']):+.1f}%"
                    if (is_zh and isinstance(cge_res.get("headline_price_shift_pct"), (int, float)))
                    else (
                        f"CGE price shift: {float(cge_res['headline_price_shift_pct']):+.1f}%"
                        if isinstance(cge_res.get("headline_price_shift_pct"), (int, float))
                        else (f"看空/担忧智能体占比: {sent[2]}%" if is_zh else f"Bearish agent share: {sent[2]}%")
                    )
                )
            ),
            48,
        ),
        _clean_str(
            f"无缓冲基线: {sens_pts[0].get('val')} · 窗口 {ctx['horizon']}"
            if (is_zh and sens_pts and isinstance(sens_pts[0], dict))
            else (
                f"Unbuffered baseline: {sens_pts[0].get('val')} over {ctx['horizon']}"
                if (sens_pts and isinstance(sens_pts[0], dict))
                else (f"经 {ctx['rounds']} 轮动态博弈持续放大" if is_zh else f"Compounds across {ctx['rounds']} dynamic rounds")
            ),
            48,
        ),
    ]

    p50_val = sens_pts[len(sens_pts) // 2].get("val") if (len(sens_pts) >= 3 and isinstance(sens_pts[len(sens_pts) // 2], dict)) else None
    right_facts = [
        _clean_str(
            f"核心主导方: {right_actor.get('name', '')}"
            if (is_zh and right_actor.get("name"))
            else (
                f"Lead actor: {right_actor.get('name', '')}"
                if right_actor.get("name")
                else (f"正向/看多智能体占比: {sent[0]}%" if is_zh else f"Supportive agent share: {sent[0]}%")
            ),
            48,
        ),
        _clean_str(
            f"50% 缓冲可收敛至: {p50_val}"
            if (is_zh and p50_val)
            else (
                f"50% buffer narrows impact to {p50_val}"
                if p50_val
                else (f"中性观望缓冲占比: {sent[1]}%" if is_zh else f"Neutral buffer share: {sent[1]}%")
            ),
            48,
        ),
        _clean_str(
            f"验证锚点: {ctx['due']} · {len(ctx['models']) or 2} 套机制校验"
            if is_zh else f"Resolution anchor: {ctx['due']} · {len(ctx['models']) or 2} solver layers",
            48,
        ),
    ]

    left_door = {
        "kicker": "门 A · 承压与风险端" if is_zh else "DOOR 1 · RISK & PRESSURE",
        "title": _clean_str(left_bar.get("label") or ("结构性承压端" if is_zh else "Exposed / High-Friction Side"), 28),
        "big": _clean_str(left_bar.get("val") or ctx["stat"], 12),
        "big_lbl": "无缓冲推演核心压力值" if is_zh else "unbuffered equilibrium pressure",
        "facts": left_facts,
        "pill": (
            f"看空情绪 {sent[2]}% · 二阶溢出风险集中"
            if is_zh else f"Bearish Sentiment {sent[2]}% · Concentrated Risk"
        ),
    }
    right_door = {
        "kicker": "门 B · 受益与缓冲端" if is_zh else "DOOR 2 · RESILIENT / BUFFERED",
        "title": _clean_str(right_bar.get("label") or ("稳健受益与缓冲端" if is_zh else "Beneficiary / Buffered Path"), 28),
        "big": _clean_str(right_bar.get("val") or f"{sent[0]}%", 12),
        "big_lbl": "相对占优或干预后稳态表现" if is_zh else "beneficiary or buffered equilibrium",
        "facts": right_facts,
        "pill": (
            f"看多/稳健 {sent[0]}% · 具备抗冲击护城河"
            if is_zh else f"Constructive {sent[0]}% · Structural Resilience"
        ),
    }

    if third_actor.get("name"):
        t_name = _clean_str(third_actor.get("name"), 24)
        t_desc = _clean_str(third_actor.get("d") or third_actor.get("detail") or ctx["insight"], 92)
        third_bar = (
            f"第三维度 ({t_name}): {t_desc}" if is_zh else f"Third Cohort ({t_name}): {t_desc}"
        )
    else:
        third_bar = _pick_flip_threshold(ctx)

    return left_door, right_door, third_bar


def _render_x_twodoors(ctx: Dict[str, Any]) -> str:
    is_zh = ctx["is_zh"]
    w, h = CARD_DIMENSIONS["x_twodoors"]
    left_d, right_d, third_bar = _build_twodoors_sides(ctx)

    serif_font = (
        '"Songti SC", "STSong", "Noto Serif CJK SC", "Source Han Serif SC", "SimSun", Georgia, serif'
        if is_zh
        else 'Georgia, "Times New Roman", "Noto Serif", serif'
    )
    sans_font = (
        '-apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC", "Microsoft YaHei", sans-serif'
        if is_zh
        else '-apple-system, BlinkMacSystemFont, "Inter", "Helvetica Neue", "Segoe UI", sans-serif'
    )

    eyebrow = (
        f"{ctx['agents']} 位智能体 · {ctx['rounds']} 轮平行推演 · 窗口 {ctx['horizon']}"
        if is_zh
        else f"{ctx['agents']} Agents · {ctx['rounds']} Simulated Rounds · {ctx['horizon']}"
    )
    h1_txt = _clean_str(ctx["title"], max_len=44 if is_zh else 74)
    h1_vlen = _visual_len(h1_txt)
    h1_size = 46 if h1_vlen <= 42 else (40 if h1_vlen <= 58 else 35)
    sub_txt = _clean_str(ctx["insight"] or ctx["seed"] or ctx["assumptions"].get("event") or "", max_len=66 if is_zh else 104)

    def _big_font(val_s: str) -> int:
        n = len(val_s)
        return 84 if n <= 6 else (72 if n <= 8 else 60)

    l_big_sz = _big_font(left_d["big"])
    r_big_sz = _big_font(right_d["big"])

    left_facts_html = "\n".join(f'          <div class="fact">• {_esc(f, 52)}</div>' for f in left_d["facts"][:3])
    right_facts_html = "\n".join(f'          <div class="fact">• {_esc(f, 52)}</div>' for f in right_d["facts"][:3])

    foot_left = (
        f"Loka World · {ctx['agents']} 位智能体 · {ctx['rounds']} 轮动态实跑"
        if is_zh
        else f"Loka World · {ctx['agents']} market agents · {ctx['rounds']} dynamic rounds"
    )

    return f"""<!DOCTYPE html>
<html lang="{'zh-CN' if is_zh else 'en'}">
<head>
<meta charset="UTF-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {w}px; height: {h}px; overflow: hidden;
    background: #FAFAF8; color: #161614;
    font-family: {sans_font};
  }}
  .wrap {{
    position: relative; width: {w}px; height: {h}px;
    padding: 48px 58px 36px 58px;
    display: flex; flex-direction: column; justify-content: space-between;
  }}
  .head {{ text-align: center; }}
  .eyebrow {{
    font-family: "SF Mono", Menlo, Consolas, monospace; font-size: 13.5px; font-weight: 700;
    letter-spacing: 1.8px; color: #7C7A72; text-transform: uppercase; margin-bottom: 12px;
  }}
  h1 {{
    font-family: {serif_font};
    font-size: {h1_size}px; font-weight: 700; line-height: 1.15; color: #161614;
    letter-spacing: -0.5px;
    display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
  }}
  .sub {{
    margin-top: 10px; font-size: 18px; color: #5B5952; font-weight: 500;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }}
  .doors {{
    display: grid; grid-template-columns: 1fr 1fr; gap: 34px;
    margin: 26px 0 20px 0; flex: 1; min-height: 0;
  }}
  .door {{
    background: #FFFFFF;
    border: 2px solid #E6E4DC;
    border-radius: 22px;
    padding: 32px 34px 26px 34px;
    display: flex; flex-direction: column; justify-content: space-between;
    box-shadow: 0 18px 40px rgba(22,22,20,0.06);
    position: relative; overflow: hidden; min-height: 0;
  }}
  .door-top {{
    position: absolute; top: 0; left: 0; right: 0; height: 8px;
  }}
  .door-left .door-top {{ background: linear-gradient(90deg, #E88B84 0%, #DC2626 100%); }}
  .door-right .door-top {{ background: linear-gradient(90deg, #7DD3B0 0%, #059669 100%); }}
  .door-kicker {{
    font-family: "SF Mono", Menlo, Consolas, monospace; font-size: 13px; font-weight: 700;
    letter-spacing: 1.5px; text-transform: uppercase; margin-bottom: 8px;
  }}
  .door-left .door-kicker {{ color: #C13B37; }}
  .door-right .door-kicker {{ color: #059669; }}
  .door-title {{
    font-family: {serif_font}; font-size: 27px; font-weight: 700;
    color: #161614; line-height: 1.22;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }}
  .big-stat {{ margin: 18px 0 14px 0; }}
  .big-num {{
    font-family: {serif_font}; font-size: 84px; font-weight: 700;
    line-height: 0.98; letter-spacing: -2px;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }}
  .door-left .big-num {{ color: #DC2626; }}
  .door-right .big-num {{ color: #059669; }}
  .big-lbl {{
    margin-top: 8px; font-size: 17.5px; font-weight: 600; color: #54524B;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }}
  .facts {{
    border-top: 1px solid #ECEAE2; padding-top: 16px;
    display: flex; flex-direction: column; gap: 12px;
  }}
  .fact {{
    font-size: 17.5px; color: #2D2C28; line-height: 1.3; font-weight: 500;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }}
  .pill {{
    margin-top: 18px; padding: 11px 16px; border-radius: 10px;
    font-family: "SF Mono", Menlo, Consolas, monospace; font-size: 14px; font-weight: 700;
    text-align: center; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }}
  .door-left .pill {{ background: #FBEAEA; color: #9E2B27; }}
  .door-right .pill {{ background: #E7F6F0; color: #065F46; }}

  .third-bar {{
    background: #F1EFE8; border: 1px solid #DFDDD4; border-radius: 14px;
    padding: 15px 24px; font-size: 17px; color: #36342F; line-height: 1.38;
    text-align: center;
    display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
  }}
  .foot {{
    margin-top: 12px; display: flex; justify-content: space-between; align-items: center;
    font-family: "SF Mono", Menlo, Consolas, monospace; font-size: 13px; color: #9E9B92;
  }}
</style>
</head>
<body>
<div class="wrap">
  <div class="head">
    <div class="eyebrow">{_esc(eyebrow, 84)}</div>
    <h1>{_esc(h1_txt)}</h1>
    <div class="sub">{_esc(sub_txt)}</div>
  </div>

  <div class="doors">
    <div class="door door-left">
      <div class="door-top"></div>
      <div>
        <div class="door-kicker">{_esc(left_d['kicker'])}</div>
        <div class="door-title">{_esc(left_d['title'], 30)}</div>
        <div class="big-stat">
          <div class="big-num" style="font-size:{l_big_sz}px;">{_esc(left_d['big'], 12)}</div>
          <div class="big-lbl">{_esc(left_d['big_lbl'], 44)}</div>
        </div>
        <div class="facts">
{left_facts_html}
        </div>
      </div>
      <div class="pill">{_esc(left_d['pill'], 52)}</div>
    </div>

    <div class="door door-right">
      <div class="door-top"></div>
      <div>
        <div class="door-kicker">{_esc(right_d['kicker'])}</div>
        <div class="door-title">{_esc(right_d['title'], 30)}</div>
        <div class="big-stat">
          <div class="big-num" style="font-size:{r_big_sz}px;">{_esc(right_d['big'], 12)}</div>
          <div class="big-lbl">{_esc(right_d['big_lbl'], 44)}</div>
        </div>
        <div class="facts">
{right_facts_html}
        </div>
      </div>
      <div class="pill">{_esc(right_d['pill'], 52)}</div>
    </div>
  </div>

  <div class="third-bar">{_esc(third_bar, 150)}</div>

  <div class="foot">
    <div>{_esc(foot_left, 88)}</div>
    <div>world.loka.global</div>
  </div>
</div>
</body>
</html>"""


# ---------------------------------------------------------------------------
# Card 3: Xiaohongshu 3:4 Cinema Cover (1200x1600)
# ---------------------------------------------------------------------------

def _xhs_cinema_svg_backdrop() -> str:
    """Bespoke Warm Obsidian x Amber x Cool Slate geometric 3D cinema diorama SVG.

    Strictly ZERO text, letters, numbers, or labels. Keeps the central viewport
    (y=500..1080) luminous golden-amber for poster composition depth.
    """
    return """<svg id="bg" viewBox="0 0 1200 1600" width="1200" height="1600" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="xMidYMid slice">
  <defs>
    <linearGradient id="skyGrad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#0D0B0A"/>
      <stop offset="30%" stop-color="#191614"/>
      <stop offset="52%" stop-color="#2A241E"/>
      <stop offset="72%" stop-color="#1C232C"/>
      <stop offset="100%" stop-color="#0E0D0C"/>
    </linearGradient>
    <radialGradient id="amberSun" cx="50%" cy="49%" r="36%">
      <stop offset="0%" stop-color="#FFF2CC" stop-opacity="0.96"/>
      <stop offset="22%" stop-color="#F3C969" stop-opacity="0.72"/>
      <stop offset="54%" stop-color="#C88A38" stop-opacity="0.30"/>
      <stop offset="100%" stop-color="#14110E" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="slateMist" cx="18%" cy="58%" r="44%">
      <stop offset="0%" stop-color="#647D99" stop-opacity="0.36"/>
      <stop offset="100%" stop-color="#14110E" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="slateMistR" cx="84%" cy="56%" r="42%">
      <stop offset="0%" stop-color="#4B6682" stop-opacity="0.34"/>
      <stop offset="100%" stop-color="#14110E" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="beamGrad" x1="50%" y1="0%" x2="50%" y2="100%">
      <stop offset="0%" stop-color="#FCE4A6" stop-opacity="0.02"/>
      <stop offset="48%" stop-color="#F3D37A" stop-opacity="0.22"/>
      <stop offset="100%" stop-color="#C98934" stop-opacity="0.0"/>
    </linearGradient>
    <linearGradient id="monolithL" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#354354"/>
      <stop offset="55%" stop-color="#1F2833"/>
      <stop offset="100%" stop-color="#12161C"/>
    </linearGradient>
    <linearGradient id="monolithLit" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#E7B966" stop-opacity="0.82"/>
      <stop offset="100%" stop-color="#8B6330" stop-opacity="0.28"/>
    </linearGradient>
    <linearGradient id="monolithR" x1="100%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#2E3B4A"/>
      <stop offset="55%" stop-color="#1A222C"/>
      <stop offset="100%" stop-color="#101318"/>
    </linearGradient>
    <linearGradient id="floorGrad" x1="50%" y1="0%" x2="50%" y2="100%">
      <stop offset="0%" stop-color="#3A2D1E"/>
      <stop offset="35%" stop-color="#1F1B18"/>
      <stop offset="100%" stop-color="#0D0B0A"/>
    </linearGradient>
    <linearGradient id="goldPath" x1="50%" y1="0%" x2="50%" y2="100%">
      <stop offset="0%" stop-color="#FCE4A6" stop-opacity="0.88"/>
      <stop offset="45%" stop-color="#D9A44B" stop-opacity="0.34"/>
      <stop offset="100%" stop-color="#181410" stop-opacity="0.0"/>
    </linearGradient>
  </defs>

  <!-- Base obsidian & cool slate atmosphere -->
  <rect width="1200" height="1600" fill="url(#skyGrad)"/>
  <rect width="1200" height="1600" fill="url(#slateMist)"/>
  <rect width="1200" height="1600" fill="url(#slateMistR)"/>

  <!-- Distant faceted slate mountain ridges -->
  <polygon points="0,890 190,680 390,820 560,740 730,835 940,660 1200,850 1200,1040 0,1040" fill="#1A222B" opacity="0.82"/>
  <polygon points="0,920 260,770 480,870 680,790 890,880 1200,740 1200,1050 0,1050" fill="#151B22" opacity="0.88"/>

  <!-- Central luminous golden cinema core -->
  <ellipse cx="600" cy="785" rx="450" ry="380" fill="url(#amberSun)"/>
  <polygon points="480,380 720,380 860,1120 340,1120" fill="url(#beamGrad)"/>

  <!-- Concentric orbital cinema rings in central viewport -->
  <circle cx="600" cy="775" r="245" fill="none" stroke="#F3D37A" stroke-opacity="0.24" stroke-width="2"/>
  <circle cx="600" cy="775" r="185" fill="none" stroke="#FDE68A" stroke-opacity="0.42" stroke-width="2.5"/>
  <circle cx="600" cy="775" r="120" fill="none" stroke="#FFF4D1" stroke-opacity="0.58" stroke-width="2"/>
  <ellipse cx="600" cy="775" rx="330" ry="72" fill="none" stroke="#E4C687" stroke-opacity="0.34" stroke-width="2" transform="rotate(-11 600 775)"/>
  <ellipse cx="600" cy="775" rx="290" ry="56" fill="none" stroke="#93B4D4" stroke-opacity="0.28" stroke-width="1.5" transform="rotate(13 600 775)"/>

  <!-- Low-poly faceted golden core prism (centerpiece) -->
  <polygon points="600,635 692,755 600,822 508,755" fill="#F5D37E" opacity="0.90"/>
  <polygon points="600,635 692,755 600,775" fill="#FFF1C2" opacity="0.92"/>
  <polygon points="600,635 508,755 600,775" fill="#D49A42" opacity="0.86"/>
  <polygon points="600,775 692,755 600,910" fill="#B87B2D" opacity="0.92"/>
  <polygon points="600,775 508,755 600,910" fill="#8C5920" opacity="0.94"/>

  <!-- Left architectural 3D monoliths with warm amber rim-light -->
  <polygon points="-20,520 215,595 215,1120 -20,1180" fill="url(#monolithL)"/>
  <polygon points="215,595 248,615 248,1105 215,1120" fill="url(#monolithLit)"/>
  <polygon points="260,670 375,710 375,1045 260,1075" fill="#1C2530" opacity="0.92"/>
  <polygon points="375,710 396,722 396,1038 375,1045" fill="#E4B865" opacity="0.62"/>

  <!-- Right architectural 3D monoliths with warm amber rim-light -->
  <polygon points="1220,500 985,585 985,1120 1220,1185" fill="url(#monolithR)"/>
  <polygon points="985,585 952,608 952,1105 985,1120" fill="url(#monolithLit)"/>
  <polygon points="940,665 825,708 825,1045 940,1075" fill="#1A222D" opacity="0.92"/>
  <polygon points="825,708 804,720 804,1038 825,1045" fill="#E4B865" opacity="0.62"/>

  <!-- Perspective horizon floor & luminous golden causeway -->
  <polygon points="0,1010 1200,1010 1200,1600 0,1600" fill="url(#floorGrad)"/>
  <polygon points="520,1010 680,1010 920,1480 280,1480" fill="url(#goldPath)"/>
  <line x1="0" y1="1010" x2="1200" y2="1010" stroke="#F3D37A" stroke-opacity="0.48" stroke-width="2"/>

  <!-- Subtle perspective grid ribs on floor -->
  <g stroke="#E4C687" stroke-opacity="0.16" stroke-width="1.2">
    <line x1="420" y1="1010" x2="90" y2="1460"/>
    <line x1="500" y1="1010" x2="290" y2="1480"/>
    <line x1="600" y1="1010" x2="600" y2="1490"/>
    <line x1="700" y1="1010" x2="910" y2="1480"/>
    <line x1="780" y1="1010" x2="1110" y2="1460"/>
    <line x1="180" y1="1085" x2="1020" y2="1085"/>
    <line x1="110" y1="1175" x2="1090" y2="1175"/>
    <line x1="40" y1="1285" x2="1160" y2="1285"/>
  </g>

  <!-- Floating low-poly amber & cool slate bokeh nodes -->
  <g opacity="0.72">
    <circle cx="430" cy="670" r="5" fill="#FDE68A"/>
    <circle cx="775" cy="655" r="6" fill="#F3D37A"/>
    <circle cx="465" cy="875" r="4" fill="#93C5FD"/>
    <circle cx="745" cy="890" r="5" fill="#FDE68A"/>
    <circle cx="318" cy="790" r="3.5" fill="#F3D37A"/>
    <circle cx="888" cy="805" r="4" fill="#93C5FD"/>
    <polygon points="485,610 495,622 485,634 475,622" fill="#F3D37A" opacity="0.65"/>
    <polygon points="718,600 728,612 718,624 708,612" fill="#E4C687" opacity="0.65"/>
  </g>
</svg>"""


def _render_xhs_cover(ctx: Dict[str, Any]) -> str:
    is_zh = ctx["is_zh"]
    w, h = CARD_DIMENSIONS["xhs_cover"]
    quant = ctx["quant"]
    r6 = ctx["report6"]
    sec5 = r6.get("sec5_sensitivity") if isinstance(r6.get("sec5_sensitivity"), dict) else {}
    sens_pts = sec5.get("points") if isinstance(sec5.get("points"), list) else []

    line1, line2 = _split_xhs_title(ctx["title"], is_zh)
    max_line_vlen = max(_visual_len(line1), _visual_len(line2))
    # Keep title in 82-92px when concise, scaling cleanly so 2 lines never wrap to 3
    if max_line_vlen <= 17:
        title_px = 92
    elif max_line_vlen <= 21:
        title_px = 84
    elif max_line_vlen <= 26:
        title_px = 70
    else:
        title_px = 58

    title_html = f"{_esc(line1)}<br/>{_esc(line2)}" if line2 else _esc(line1)

    if is_zh:
        sub_serif_html = f'<span class="gold">{ctx["agents"]} 位智能体</span> · {ctx["rounds"]} 轮实跑'
    else:
        sub_serif_html = f'<span class="gold">{ctx["agents"]} Agents</span> · {ctx["rounds"]} Rounds'

    metric_lbl = _clean_str(ctx["assumptions"].get("metric") or "", 18)
    if is_zh:
        cond_html = (
            f'核心落点 <span class="hl">{_esc(ctx["stat"], 16)}</span> · '
            f'<span class="hl">{_esc(metric_lbl or "多主体均衡", 18)}</span> · '
            f'{_esc(ctx["horizon"], 16)}实测'
        )
    else:
        cond_html = (
            f'Verdict <span class="hl">{_esc(ctx["stat"], 16)}</span> · '
            f'<span class="hl">{_esc(metric_lbl or "Equilibrium", 20)}</span> · '
            f'{_esc(ctx["horizon"], 16)}'
        )

    models_list = ctx["models"]
    models_str = " / ".join(models_list) if models_list else ("IO / CGE" if is_zh else "IO / CGE")
    stakeholder_cnt = len(ctx["insts"]) + len(ctx["cohorts"])

    # 3-column methodology grid
    if is_zh:
        mc_kicker = f"LOKA WORLD 模拟架构 · 多智能体 × {models_str} 实跑"
        box1_title = f"{ctx['agents']} 位智能体博弈"
        box1_desc = f"{max(2, stakeholder_cnt)} 类机构与受影响群体，{ctx['rounds']} 轮动态互动与立场演化"

        if models_list:
            mc_trials = int((quant.get("mc") or {}).get("trials") or 1000) if isinstance(quant.get("mc"), dict) else 0
            box2_title = f"{models_str} 量化求解"
            if mc_trials:
                box2_desc = f"并行求解结构均衡与 {mc_trials:,} 次蒙特卡洛随机路径交叉验证"
            else:
                box2_desc = "列昂惕夫投入产出溢出叠加瓦尔拉斯一般均衡迭代出清"
        else:
            box2_title = f"{max(2, stakeholder_cnt)} 类利益方矩阵"
            box2_desc = "完整刻画核心机构决策权、群体切换成本与行为约束"

        box3_title = f"{ctx['horizon']} 敏感度压测"
        if len(sens_pts) >= 3 and isinstance(sens_pts[0], dict) and isinstance(sens_pts[-1], dict):
            box3_desc = f"0% 无缓冲 ({_clean_str(sens_pts[0].get('val'), 12)}) 至 100% 满额 ({_clean_str(sens_pts[-1].get('val'), 12)}) 五档压测"
        else:
            box3_desc = f"追踪二阶溢出拐点与现实锚点 ({ctx['due']}) 验收区间"

        disclaimer = "Loka World 多智能体沙盘推演 · 公开市场规则与结构化模型样本 · 仅供参考"
    else:
        mc_kicker = f"LOKA WORLD ARCHITECTURE · MULTI-AGENT × {models_str}"
        box1_title = f"{ctx['agents']} Agents · {ctx['rounds']}R"
        box1_desc = f"{max(2, stakeholder_cnt)} institutional & public cohorts evolving across {ctx['rounds']} rounds"

        if models_list:
            mc_trials = int((quant.get("mc") or {}).get("trials") or 1000) if isinstance(quant.get("mc"), dict) else 0
            box2_title = f"{models_str} Engine"
            if mc_trials:
                box2_desc = f"Structural equilibrium paired with {mc_trials:,} seeded Monte Carlo trials"
            else:
                box2_desc = "Input-Output spillover multipliers coupled with Walrasian CGE clearing"
        else:
            box2_title = f"{max(2, stakeholder_cnt)} Actor Groups"
            box2_desc = "Explicit institutional authority, switching friction, and response rules"

        box3_title = f"{ctx['horizon']} Stress"
        if len(sens_pts) >= 3 and isinstance(sens_pts[0], dict) and isinstance(sens_pts[-1], dict):
            box3_desc = f"5-level buffer sweep from {_clean_str(sens_pts[0].get('val'), 12)} (0%) to {_clean_str(sens_pts[-1].get('val'), 12)} (100%)"
        else:
            box3_desc = f"Tracks second-order inflection and resolution anchor ({ctx['due']})"

        disclaimer = "Loka World Multi-Agent Simulation · Structural Model Output · For Reference Only"

    serif_font = (
        '"Songti SC", "STSong", "Noto Serif CJK SC", "Source Han Serif SC", "SimSun", Georgia, serif'
        if is_zh
        else 'Georgia, "Times New Roman", "Noto Serif", serif'
    )
    sans_font = (
        '-apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC", "Microsoft YaHei", sans-serif'
        if is_zh
        else '-apple-system, BlinkMacSystemFont, "Inter", "Helvetica Neue", "Segoe UI", sans-serif'
    )

    bg_svg = _xhs_cinema_svg_backdrop()

    return f"""<!DOCTYPE html>
<html lang="{'zh-CN' if is_zh else 'en'}">
<head>
<meta charset="UTF-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {w}px; height: {h}px; overflow: hidden;
    background: #14110E;
    font-family: {sans_font};
    color: #FFFFFF;
  }}
  #canvas {{ position: relative; width: {w}px; height: {h}px; overflow: hidden; background: #14110E; }}

  /* Full-bleed bespoke 3D geometric cinema SVG backdrop */
  #bg {{
    position: absolute; inset: 0; width: {w}px; height: {h}px;
    display: block; z-index: 1;
  }}
  #cinema-scrim {{
    position: absolute; inset: 0; z-index: 2; pointer-events: none;
    background:
      linear-gradient(180deg,
        rgba(15,12,10,0.88) 0%,
        rgba(15,12,10,0.68) 24%,
        rgba(15,12,10,0.14) 42%,
        rgba(15,12,10,0.06) 62%,
        rgba(14,11,9,0.74) 77%,
        rgba(12,10,8,0.92) 100%);
  }}

  /* Editorial Movie-Poster Serif Header */
  #header-zone {{
    position: absolute; top: 92px; left: 52px; right: 52px; z-index: 12;
    display: flex; flex-direction: column; align-items: center; text-align: center;
  }}
  #main-title {{
    font-family: {serif_font};
    font-size: {title_px}px; font-weight: 900; line-height: 1.15; letter-spacing: 0.8px;
    color: #FFFFFF;
    -webkit-text-stroke: 0.8px rgba(255,255,255,0.20);
    text-shadow: 0 6px 26px rgba(0,0,0,0.86);
    margin-bottom: 16px;
    max-width: 1096px;
  }}
  #sub-serif {{
    font-family: {serif_font};
    font-size: 56px; font-weight: 800; line-height: 1.16; letter-spacing: 1.2px;
    color: #FFFFFF;
    -webkit-text-stroke: 0.5px rgba(255,255,255,0.15);
    text-shadow: 0 4px 20px rgba(0,0,0,0.86);
    margin-bottom: 18px;
  }}
  #sub-serif .gold {{ color: #F3D37A; }}
  .gold-rule {{
    width: 160px; height: 3px; border-radius: 99px; margin-bottom: 20px;
    background: linear-gradient(90deg, rgba(243,211,122,0), #F3D37A, rgba(243,211,122,0));
  }}
  #cond-line {{
    font-size: 31px; font-weight: 600; color: rgba(255,255,255,0.92);
    letter-spacing: 0.6px; text-shadow: 0 2px 12px rgba(0,0,0,0.92);
    max-width: 1080px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }}
  #cond-line .hl {{ color: #FDE68A; font-weight: 700; }}

  /* Bottom Solid-Translucent Methodology Card (opaque dark fill for clean rounded corners) */
  #method-card {{
    position: absolute; bottom: 76px; left: 56px; right: 56px; z-index: 15;
    background: rgba(18, 16, 14, 0.86);
    border: 1.5px solid rgba(243, 211, 122, 0.42);
    border-radius: 26px;
    padding: 24px 28px;
    box-shadow: 0 20px 50px rgba(0,0,0,0.55);
  }}
  .mc-kicker {{
    font-family: "SF Mono", Menlo, Consolas, monospace; font-size: 20px; font-weight: 700;
    letter-spacing: 1.1px; color: #F3D37A; margin-bottom: 18px;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }}
  .mc-grid {{
    display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px;
  }}
  .mc-box {{
    background: rgba(255,255,255,0.06);
    border: 1px solid rgba(255,255,255,0.14);
    border-radius: 18px;
    padding: 18px 16px;
    display: flex; flex-direction: column; gap: 9px;
    overflow: hidden;
  }}
  .mc-num {{
    font-family: {serif_font};
    font-size: {'27px' if is_zh else '24px'}; font-weight: 800; color: #F3D37A; line-height: 1.16;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }}
  .mc-desc {{
    font-size: 20px; line-height: 1.42; color: rgba(248,250,252,0.88); font-weight: 500;
    display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden;
  }}

  #disclaimer {{
    position: absolute; bottom: 26px; left: 24px; right: 24px; z-index: 25;
    text-align: center; font-size: 18.5px; font-weight: 500;
    color: rgba(255,255,255,0.68); text-shadow: 0 1px 4px rgba(0,0,0,0.8);
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }}
</style>
</head>
<body>
<div id="canvas">
  {bg_svg}
  <div id="cinema-scrim"></div>

  <div id="header-zone">
    <div id="main-title">{title_html}</div>
    <div id="sub-serif">{sub_serif_html}</div>
    <div class="gold-rule"></div>
    <div id="cond-line">{cond_html}</div>
  </div>

  <div id="method-card">
    <div class="mc-kicker">{_esc(mc_kicker, 64)}</div>
    <div class="mc-grid">
      <div class="mc-box">
        <div class="mc-num">{_esc(box1_title, 22)}</div>
        <div class="mc-desc">{_esc(box1_desc, 72)}</div>
      </div>
      <div class="mc-box">
        <div class="mc-num">{_esc(box2_title, 22)}</div>
        <div class="mc-desc">{_esc(box2_desc, 72)}</div>
      </div>
      <div class="mc-box">
        <div class="mc-num">{_esc(box3_title, 22)}</div>
        <div class="mc-desc">{_esc(box3_desc, 72)}</div>
      </div>
    </div>
  </div>

  <div id="disclaimer">{_esc(disclaimer, 88)}</div>
</div>
</body>
</html>"""


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def _render_outcome_card(ctype: str, verdict: dict, lang: str) -> str:
    """A plan comparison, a conditional estimate and an unpriced question can all be shared."""
    pack = verdict.get(lang) or verdict
    metric = pack.get("metric") or verdict["metric"]
    zh = lang == "zh"
    w, h = CARD_DIMENSIONS[ctype]
    cover = ctype == "xhs_cover"
    split = ctype == "x_twodoors"
    unknown = metric["status"] == "insufficient"
    label = metric.get("label_" + lang) or ""
    status = {
        "insufficient": ("尚需验证", "Evidence needed"),
        "scenario": ("情景估算", "Scenario estimate"),
        "conditional": ("条件测算", "Conditional scenario"),
        "computed": ("测算结果", "Calculated result"),
    }[metric["status"]][0 if zh else 1]
    horizon = metric.get("horizon") or ""
    title = pack.get("title")
    description = pack.get("historical_warning") or pack.get("insight")
    if unknown:
        description = metric.get("reason_" + lang) or description
    rows = []
    for bar in ([] if unknown else pack.get("bars") or []):
        rows.append((_esc(bar.get("label")), _esc(bar.get("val"))))
    leaders = [b["label"] for b in pack.get("bars") or [] if b["val"] == pack.get("stat")]
    if len(leaders) == 1:
        label = leaders[0] + " · " + label
    if rows:
        description = ((pack.get("report6") or {}).get("sec1_summary") or {}).get("lead") or description
    if not rows and not pack.get("historical_warning"):
        sections = pack.get("report6") or {}
        for key in ("sec5_sensitivity", "sec6_resolution"):
            section = sections.get(key) or {}
            body = section.get("lead") or section.get("method")
            if body and body != description:
                rows.append((_esc(section.get("title")), _esc(body)))
    details = "".join(f"<section><strong>{name}</strong><p>{value}</p></section>"
                      for name, value in rows[:6])
    color = "#f0c596" if cover else "#2148c0"
    background = _xhs_cinema_svg_backdrop() if cover else ""
    columns = 2 if len(rows) > 1 and (split or len(rows) > 3) else 1
    if split and not unknown and len(rows) > 2:
        columns = 3
    return f"""<!doctype html><html lang="{lang}"><meta charset="utf-8">
<style>
*{{box-sizing:border-box;margin:0}}body{{font-family:Arial,'Noto Sans CJK SC',sans-serif;
background:{'#111' if cover else '#faf9f6'};color:{'#fff' if cover else '#141923'};width:{w}px;height:{h}px;overflow:hidden}}
#bg{{position:absolute;inset:0;opacity:.4}}main{{position:relative;padding:5%;height:100%;display:flex;flex-direction:column;gap:30px}}
header,footer{{display:flex;justify-content:space-between;font-size:24px;letter-spacing:.04em}}
header{{font-weight:700}}footer{{margin-top:auto;border-top:1px solid;padding-top:22px}}
h1,h2,p,strong{{overflow-wrap:anywhere;display:-webkit-box;-webkit-box-orient:vertical;overflow:hidden}}
h1{{font-size:{66 if cover else 51}px;line-height:1.15;letter-spacing:-.025em;-webkit-line-clamp:3}}
h2{{font-size:{54 if cover else 36}px;line-height:1.2;color:{color};-webkit-line-clamp:2}}
article{{display:grid;grid-template-columns:{'1fr' if split or cover or not details else '1fr 1fr'};gap:38px;align-items:center;flex:1;min-height:0}}
aside{{display:grid;grid-template-columns:repeat({columns},minmax(0,1fr));gap:20px}}
section{{border-top:2px solid;padding-top:16px;min-width:0}}
strong{{font-size:{34 if cover else 24}px;-webkit-line-clamp:2}}
p{{font-size:{38 if cover else 28}px;line-height:1.35;-webkit-line-clamp:{5 if cover else 3}}}
section p{{font-size:{(31 if cover else 24) if unknown else (52 if cover else 36)}px;color:{color};-webkit-line-clamp:{3 if unknown else 1}}}
b{{display:block;font-size:{100 if cover else 72}px;margin:12px 0;letter-spacing:-.04em}}
main.split{{padding:48px 60px;gap:24px}}
.split h1{{font-size:44px;line-height:1.12}}
.split h2{{font-size:30px}}
.split article{{gap:20px}}
.split p{{font-size:24px;-webkit-line-clamp:2}}
.split section p{{font-size:{24 if unknown else 34}px}}
.split b{{font-size:60px;margin:6px 0}}
.split strong{{font-size:23px}}
</style><body>{background}<main class="{'split' if split else 'single'}"><header><span>LOKA WORLD</span><span>{_esc(' · '.join(filter(None, [status, horizon])))}</span></header>
<h1>{_esc(title)}</h1><article><div><h2>{_esc(label)}</h2>
{'' if unknown else '<b>' + _esc(pack.get('stat')) + '</b>'}
<p>{_esc(description)}</p></div><aside>{details}</aside></article>
<footer><span>world.loka.global</span><span>{_esc(verdict.get('id'))}</span></footer></main></body></html>"""


def build_card_html(
    card_type: str,
    verdict: dict,
    lang: str = "zh",
    quant: Optional[dict] = None,
) -> Tuple[str, int, int]:
    """Build deterministic self-contained HTML + (width, height) for a social card."""
    ctype = str(card_type or "").strip().lower()
    if ctype not in VALID_CARD_TYPES:
        raise ValueError(f"Unsupported card_type '{card_type}'. Valid: {', '.join(VALID_CARD_TYPES)}")

    w, h = CARD_DIMENSIONS[ctype]
    verdict = publication_view(verdict)
    if verdict.get("metric"):
        return _render_outcome_card(ctype, verdict, _norm_lang(lang)), w, h
    ctx = _resolve_view(verdict, lang=lang, quant=quant)

    if ctype == "x_summary":
        html_out = _render_x_summary(ctx)
    elif ctype == "x_twodoors":
        html_out = _render_x_twodoors(ctx)
    else:
        html_out = _render_xhs_cover(ctx)

    # Final hard guard: guarantee zero em-dashes anywhere in HTML output
    if "\u2014" in html_out or "\u2015" in html_out:
        html_out = _EM_DASH_RE.sub(" · ", html_out)

    return html_out, w, h


def _is_cache_fresh(out_path: Path, verdict_path: Path) -> bool:
    if not out_path.exists():
        return False
    try:
        st_out = out_path.stat()
        if st_out.st_size <= 0:
            return False
        if verdict_path.exists() and verdict_path.stat().st_mtime > st_out.st_mtime:
            return False
        return True
    except OSError:
        return False


def render_social_card_png(
    project_dir: Path,
    project_id: str,
    card_type: str,
    lang: str = "zh",
    force: bool = False,
) -> Path:
    """Render (or return cached) social card PNG using headless Playwright Chromium."""
    ctype = str(card_type or "").strip().lower()
    if ctype not in VALID_CARD_TYPES:
        raise ValueError(f"Unsupported card_type '{card_type}'")

    norm_lang = _norm_lang(lang)
    pdir = Path(project_dir)
    if not pdir.exists() or not pdir.is_dir():
        raise FileNotFoundError(f"project directory not found: {pdir}")

    out_path = pdir / f"05g_card_v3_{ctype}_{norm_lang}.png"
    verdict_path = pdir / VERDICT_CACHE_FILENAME

    if not force and _is_cache_fresh(out_path, verdict_path):
        return out_path

    # Load verdict (creating/caching 05f_verdict.json deterministically if absent)
    verdict = ensure_v2_verdict(pdir, project_id)

    # Re-check cache after ensure_v2_verdict in case 05f_verdict.json existed already
    if not force and _is_cache_fresh(out_path, verdict_path):
        return out_path

    quant: Optional[dict] = None
    quant_path = pdir / "04b_econ_quant.json"
    if quant_path.exists():
        try:
            loaded_q = json.loads(quant_path.read_text(encoding="utf-8-sig"))
            if isinstance(loaded_q, dict):
                quant = loaded_q
        except Exception:
            quant = None

    html_doc, width, height = build_card_html(ctype, verdict, lang=norm_lang, quant=quant)

    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("playwright unavailable") from exc

    with _RENDER_SEMAPHORE:
        if not force and _is_cache_fresh(out_path, verdict_path):
            return out_path

        tmp_path = pdir / f".05g_card_{ctype}_{norm_lang}.{os.getpid()}.{threading.get_ident()}.tmp.png"
        try:
            with sync_playwright() as p:
                try:
                    browser = p.chromium.launch(
                        headless=True,
                        args=[
                            "--no-sandbox",
                            "--disable-gpu",
                            "--disable-dev-shm-usage",
                            "--use-gl=angle",
                            "--use-angle=swiftshader",
                        ],
                    )
                except Exception as exc:
                    raise RuntimeError(f"playwright unavailable: {exc}") from exc

                try:
                    page = browser.new_page(
                        viewport={"width": width, "height": height},
                        device_scale_factor=1,
                    )
                    page.set_content(html_doc, wait_until="load")
                    page.wait_for_timeout(150)
                    page.screenshot(path=str(tmp_path))
                finally:
                    browser.close()

            os.replace(str(tmp_path), str(out_path))
            return out_path
        finally:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
