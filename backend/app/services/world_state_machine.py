"""
Multi-Year Stepped World State Machine (P0-2).

Replaces "all 200 agents debating at Year 1 about what might happen in 5 years"
with explicit round-to-time mapping and deterministic cross-round state
carry-over:
  - Round r executes in OASIS -> produces real agent actions
  - advance_world_state() deterministically updates explicit World State
    Variables from those actions + cross-variable lag couplings (snowballing)
  - format_round_state_brief() hard-injects the realized state update into the
    OASIS feed at the start of Round r+1 so agents react to realized changes
  - world_state.json is persisted after every round and forwarded to the
    Calculation Ledger and ReportAgent.
"""

from __future__ import annotations

import math
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple


try:
    from .horizon_utils import parse_horizon as _parse_horizon
except ImportError:  # standalone import fallback
    from horizon_utils import parse_horizon as _parse_horizon

_UP_WORDS = re.compile(
    r"\b(increase|increases|rising|rise|surge|surges|spike|grow|growth|higher|escalat|"
    r"overload|burnout|bottleneck|backlog|shortage|deficit|attrition|turnover|defect|"
    r"incident|outage|cost|premium|inflation|pressure|strain|delay|expand|boom)\b|"
    r"上升|增长|增加|飙升|紧张|过载|短缺|缺口|上升|成本增加|故障|积压|流失|涨价|承压",
    re.IGNORECASE,
)

_DOWN_WORDS = re.compile(
    r"\b(decrease|decreases|drop|drops|decline|fall|falls|cut|cuts|freeze|halt|shrink|"
    r"reduce|reduction|lower|saving|savings|efficienc|relie|stabiliz|recover|cool|slump|"
    r"compress|layoff|stop hiring|slowdown|fall off)\b|"
    r"下降|减少|缩减|停招|冻结|下滑|降低|节省|缓解|压缩|回落|裁员|放缓|萎缩",
    re.IGNORECASE,
)

_PCT_RE = re.compile(r"([+\-−]?\d+(?:\.\d+)?)\s*%")


def is_multi_year_horizon(time_horizon: Optional[str]) -> bool:
    return bool(_parse_horizon(time_horizon)["is_multi_year"])


def build_round_schedule(
    time_horizon: str,
    total_rounds: int,
    *,
    start_year: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Map simulation rounds 1..total_rounds to explicit real calendar checkpoints.

    Supports ANY dynamic horizon (`3d`, `4w`, `6m`, `52w`, `18m`, `2y`, `5y`, `7y`, `20y`, etc.).
    """
    n = max(1, int(total_rounds or 1))
    hinfo = _parse_horizon(time_horizon)
    y0 = int(start_year or datetime.utcnow().year)
    schedule: List[Dict[str, Any]] = []

    if hinfo["is_multi_year"]:
        span_years_f = float(hinfo["years"])
        span_years = max(2, int(round(span_years_f)))
        # For sub-2-year multi-year spans like 18m, show Month checkpoints
        if hinfo["unit"] == "m" and hinfo["value"] < 24:
            span_mo = int(hinfo["value"])
            for r in range(1, n + 1):
                frac = r / float(n)
                mo = max(1, min(span_mo, int(round(frac * span_mo))))
                cal_year = y0 + (mo - 1) // 12
                schedule.append({
                    "round": r,
                    "period_label": f"Month {mo} ({cal_year})",
                    "calendar_year": cal_year,
                    "elapsed_years": round(mo / 12.0, 2),
                })
            return schedule

        for r in range(1, n + 1):
            frac = r / float(n)
            yr_offset = round(frac * span_years, 1)
            yr_num = max(1, min(span_years, int(round(frac * span_years))))
            cal_year = y0 + yr_num - 1
            if n == span_years:
                label = f"Year {r} ({y0 + r - 1})"
                cal_year = y0 + r - 1
            elif r == 1:
                label = f"Year 1 ({y0} · Initial Shock)"
                cal_year = y0
            elif r == n:
                label = f"Year {span_years} ({y0 + span_years - 1} · Endgame)"
                cal_year = y0 + span_years - 1
            else:
                label = f"Year {yr_num} ({cal_year})"
            schedule.append({
                "round": r,
                "period_label": label,
                "calendar_year": cal_year,
                "elapsed_years": yr_offset,
            })
        return schedule

    # 6m..12m / 52w → monthly calendar checkpoints
    if hinfo["chart_unit"] == "Month":
        span_mo = max(1, int(hinfo["chart_span"]))
        for r in range(1, n + 1):
            mo = max(1, min(span_mo, int(round((r / float(n)) * span_mo))))
            q = ((mo - 1) % 12) // 3 + 1
            cal_year = y0 + (mo - 1) // 12
            schedule.append({
                "round": r,
                "period_label": f"Month {mo} (Q{q} {cal_year})",
                "calendar_year": cal_year,
                "elapsed_years": round(mo / 12.0, 2),
            })
        return schedule

    unit, span = hinfo["chart_unit"], max(1, int(hinfo["chart_span"]))
    for r in range(1, n + 1):
        step_val = max(1, int(round((r / float(n)) * span)))
        schedule.append({
            "round": r,
            "period_label": f"{unit} {step_val}",
            "calendar_year": y0,
            "elapsed_years": round((r / float(n)) * float(hinfo["years"]), 3),
        })
    return schedule


def _slug(name: str, fallback: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", (name or "").lower()).strip("_")
    return s[:36] or fallback


def _default_variables_for_topic(requirement: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Domain-tailored state variables + cross-variable lag couplings."""
    low = (requirement or "").lower()
    if re.search(r"\b(junior|engineer|developer|hiring|software|tech)\b|初级|工程师|程序员|停招", low):
        vars_ = [
            {
                "id": "junior_headcount_index",
                "name": "Junior Engineer Headcount Index",
                "unit": "index (100=baseline)",
                "initial_value": 100.0,
                "min_val": 10.0,
                "max_val": 150.0,
                "polarity": "negative_on_freeze",
                "keywords": ["junior", "entry", "hiring", "freeze", "headcount", "grad", "初级", "停招", "应届"],
                "base_drift": -12.0,
            },
            {
                "id": "mid_level_pipeline_index",
                "name": "Mid-Level Talent Pipeline Index",
                "unit": "index (100=baseline)",
                "initial_value": 100.0,
                "min_val": 20.0,
                "max_val": 140.0,
                "polarity": "lagged_supply",
                "keywords": ["mid-level", "pipeline", "promotion", "talent", "ladder", "hollow", "中级", "断层", "梯队"],
                "base_drift": -3.0,
            },
            {
                "id": "senior_workload_index",
                "name": "Senior Engineer Load & Review Burden",
                "unit": "index (100=baseline)",
                "initial_value": 100.0,
                "min_val": 60.0,
                "max_val": 200.0,
                "polarity": "strain",
                "keywords": ["senior", "review", "burnout", "on-call", "overload", "attrition", "retention", "资深", "审查", "过载", "离职"],
                "base_drift": 4.0,
            },
            {
                "id": "codebase_defect_index",
                "name": "Production Defect & Tech-Debt Index",
                "unit": "index (100=baseline)",
                "initial_value": 100.0,
                "min_val": 50.0,
                "max_val": 220.0,
                "polarity": "strain",
                "keywords": ["defect", "bug", "incident", "outage", "sre", "tech debt", "quality", "reliability", "故障", "缺陷", "技术债"],
                "base_drift": 3.0,
            },
            {
                "id": "net_payroll_cost_index",
                "name": "All-In Engineering Cost Index (Payroll + AI + Retention)",
                "unit": "index (100=baseline)",
                "initial_value": 100.0,
                "min_val": 55.0,
                "max_val": 145.0,
                "polarity": "cost",
                "keywords": ["cost", "saving", "token", "compute", "salary", "premium", "budget", "cfo", "成本", "节省", "溢价", "预算"],
                "base_drift": -4.0,
            },
        ]
        couplings = [
            {"from": "junior_headcount_index", "to": "mid_level_pipeline_index", "weight": 0.45, "lag_note": "Junior freeze hollows out mid-level promotions 1–2 years later"},
            {"from": "mid_level_pipeline_index", "to": "senior_workload_index", "weight": -0.40, "lag_note": "Mid-level shortage pushes review and on-call burden onto seniors"},
            {"from": "senior_workload_index", "to": "codebase_defect_index", "weight": 0.35, "lag_note": "Overloaded senior reviewers let more subtle AI code defects slip into production"},
            {"from": "senior_workload_index", "to": "net_payroll_cost_index", "weight": 0.30, "lag_note": "Senior burnout drives retention pay premiums and hiring costs"},
            {"from": "codebase_defect_index", "to": "net_payroll_cost_index", "weight": 0.25, "lag_note": "Incident remediation and SRE overhead eat into headline payroll savings"},
        ]
        return vars_, couplings

    return [], []


def init_world_state(
    requirement: str,
    *,
    key_variables: Optional[List[str]] = None,
    time_horizon: str = "4w",
    total_rounds: int = 5,
    baseline_anchors: Optional[Dict[str, Any]] = None,
    start_year: Optional[int] = None,
) -> Dict[str, Any]:
    """Initialize explicit tracked World State Variables for stepped execution."""
    y0 = int(start_year or (baseline_anchors or {}).get("as_of_year") or datetime.utcnow().year)
    schedule = build_round_schedule(time_horizon, total_rounds, start_year=y0)
    domain_vars, couplings = _default_variables_for_topic(requirement)

    variables: List[Dict[str, Any]] = []
    if domain_vars:
        for v in domain_vars:
            variables.append({
                **v,
                "current_value": float(v["initial_value"]),
                "history": [{
                    "round": 0,
                    "period_label": f"Baseline ({y0})",
                    "value": float(v["initial_value"]),
                    "delta": 0.0,
                    "drivers": ["Initial calibrated baseline"],
                }],
            })
    else:
        raw_kv = [str(k).strip() for k in (key_variables or []) if str(k).strip()][:5]
        if not raw_kv:
            raw_kv = [
                "Market Demand & Activity Index",
                "Operating Cost & Margin Pressure Index",
                "Supply & Capacity Utilization Index",
                "Participant Confidence & Stability Index",
            ]
        for i, name in enumerate(raw_kv):
            vid = _slug(name, f"var_{i + 1}")
            kws = [w for w in re.split(r"[\s,/()\-·]+", name.lower()) if len(w) >= 2]
            variables.append({
                "id": vid,
                "name": name[:80],
                "unit": "index (100=baseline)",
                "initial_value": 100.0,
                "current_value": 100.0,
                "min_val": 20.0,
                "max_val": 200.0,
                "polarity": "neutral",
                "keywords": kws[:8],
                "base_drift": 0.0,
                "history": [{
                    "round": 0,
                    "period_label": f"Baseline ({y0})",
                    "value": 100.0,
                    "delta": 0.0,
                    "drivers": ["Initial calibrated baseline"],
                }],
            })
        # Light sequential coupling across tracked variables so shocks propagate
        for i in range(len(variables) - 1):
            couplings.append({
                "from": variables[i]["id"],
                "to": variables[i + 1]["id"],
                "weight": 0.22,
                "lag_note": f"Carry-over transmission from {variables[i]['name']} to {variables[i + 1]['name']}",
            })

    return {
        "requirement": (requirement or "")[:400],
        "time_horizon": str(time_horizon or "4w").lower(),
        "is_multi_year": is_multi_year_horizon(time_horizon),
        "start_year": y0,
        "total_rounds": max(1, int(total_rounds or 1)),
        "current_round": 0,
        "schedule": schedule,
        "variables": variables,
        "couplings": couplings,
        "timeline": [{
            "round": 0,
            "period_label": f"Baseline ({y0})",
            "snapshot": {v["id"]: v["current_value"] for v in variables},
            "action_count": 0,
            "summary": "Calibrated baseline state before Round 1.",
        }],
    }


def _extract_action_text(action: Dict[str, Any]) -> str:
    if not isinstance(action, dict):
        return ""
    args = action.get("action_args") if isinstance(action.get("action_args"), dict) else {}
    for key in ("content", "text", "body", "comment", "message"):
        val = args.get(key) or action.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def advance_world_state(
    state: Dict[str, Any],
    *,
    round_num: int,
    actions: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Deterministically advance World State Variables after Round `round_num`."""
    if not isinstance(state, dict) or not state.get("variables"):
        return state

    r_idx = max(1, int(round_num))
    schedule = state.get("schedule") or []
    period = next((s for s in schedule if s.get("round") == r_idx), None)
    period_label = (period or {}).get("period_label") or f"Round {r_idx}"
    is_my = bool(state.get("is_multi_year"))

    # Collect texts from this round's actions
    texts: List[Tuple[str, str]] = []
    for a in (actions or []):
        txt = _extract_action_text(a)
        if txt:
            who = str(a.get("agent_name") or f"Agent_{a.get('agent_id', '?')}")
            texts.append((who, txt))

    # Capture previous-round deltas for lag couplings
    prev_deltas: Dict[str, float] = {}
    for v in state["variables"]:
        hist = v.get("history") or []
        prev_deltas[v["id"]] = float(hist[-1].get("delta", 0.0)) if hist else 0.0

    couplings = state.get("couplings") or []
    round_snapshot: Dict[str, float] = {}
    round_drivers: List[str] = []

    for v in state["variables"]:
        vid = v["id"]
        kws = [k.lower() for k in (v.get("keywords") or []) if k]
        up_hits = 0
        down_hits = 0
        matched_posts = 0
        cited_pcts: List[float] = []
        top_actor = ""

        for who, txt in texts:
            low = txt.lower()
            is_match = any(k in low for k in kws) if kws else True
            if not is_match:
                continue
            matched_posts += 1
            if not top_actor:
                top_actor = who
            u = len(_UP_WORDS.findall(txt))
            d = len(_DOWN_WORDS.findall(txt))
            up_hits += u
            down_hits += d
            for pm in _PCT_RE.findall(txt):
                try:
                    pv = float(pm.replace("−", "-"))
                    if -60.0 <= pv <= 60.0 and pv != 0.0:
                        cited_pcts.append(pv)
                except ValueError:
                    pass

        # 1. Direct agent signal pressure (-1..+1)
        denom = max(1, up_hits + down_hits)
        signal_ratio = (up_hits - down_hits) / float(denom) if (up_hits + down_hits) > 0 else 0.0
        # Multi-year rounds represent larger elapsed time steps than hourly rounds
        step_scale = 8.0 if is_my else 4.5
        direct_delta = signal_ratio * step_scale

        # Lightly blend explicit agent-proposed percentage magnitude (capped)
        if cited_pcts:
            med_pct = sorted(cited_pcts)[len(cited_pcts) // 2]
            signed_mag = min(8.0, abs(med_pct) * 0.2)
            if signal_ratio != 0.0:
                direct_delta += math.copysign(signed_mag * 0.35, signal_ratio)

        # 2. Structural base drift (for multi-year compounding shocks)
        drift = float(v.get("base_drift") or 0.0) * (1.0 if is_my else 0.25)

        # 3. Lagged cross-variable coupling from previous round's realized shifts
        coupling_delta = 0.0
        coupling_notes: List[str] = []
        for cp in couplings:
            if cp.get("to") == vid:
                src_d = prev_deltas.get(cp.get("from"), 0.0)
                if abs(src_d) >= 0.5:
                    eff = src_d * float(cp.get("weight") or 0.0)
                    coupling_delta += eff
                    if abs(eff) >= 1.0 and cp.get("lag_note"):
                        coupling_notes.append(cp["lag_note"])

        # Combine and bound per-round shift for realism
        raw_delta = direct_delta + drift + coupling_delta
        max_step = 18.0 if is_my else 10.0
        bounded_delta = max(-max_step, min(max_step, round(raw_delta, 1)))

        old_val = float(v.get("current_value", 100.0))
        lo = float(v.get("min_val", 10.0))
        hi = float(v.get("max_val", 220.0))
        new_val = round(max(lo, min(hi, old_val + bounded_delta)), 1)
        actual_delta = round(new_val - old_val, 1)

        drivers: List[str] = []
        if matched_posts:
            drivers.append(f"{matched_posts} agent signals (+{up_hits}/-{down_hits}, e.g. {top_actor})")
        if coupling_notes:
            drivers.append(coupling_notes[0])
        if not drivers:
            drivers.append("Structural trend carry-over")

        v["current_value"] = new_val
        v.setdefault("history", []).append({
            "round": r_idx,
            "period_label": period_label,
            "value": new_val,
            "delta": actual_delta,
            "cumulative_delta": round(new_val - float(v.get("initial_value", 100.0)), 1),
            "drivers": drivers[:2],
        })
        round_snapshot[vid] = new_val
        if abs(actual_delta) >= 1.5:
            sign = "+" if actual_delta > 0 else ""
            round_drivers.append(f"{v['name']} {sign}{actual_delta:.1f} -> {new_val:.1f}")

    state["current_round"] = r_idx
    state.setdefault("timeline", []).append({
        "round": r_idx,
        "period_label": period_label,
        "snapshot": round_snapshot,
        "action_count": len(texts),
        "summary": "; ".join(round_drivers[:4]) or f"{period_label}: moderate adjustment across {len(texts)} actions.",
    })
    return state


def format_round_state_brief(state: Optional[Dict[str, Any]], next_round_num: int) -> str:
    """Hard-injected bulletin posted into OASIS at the start of Round `next_round_num`."""
    if not isinstance(state, dict) or not state.get("variables"):
        return ""
    schedule = state.get("schedule") or []
    cur_r = int(state.get("current_round") or 0)
    nxt = next((s for s in schedule if s.get("round") == next_round_num), None)
    prev = next((s for s in schedule if s.get("round") == cur_r), None)
    nxt_label = (nxt or {}).get("period_label") or f"Round {next_round_num}"
    prev_label = (prev or {}).get("period_label") or f"Round {cur_r}"

    lines = [
        f"[{nxt_label.upper()} — REALIZED WORLD STATE UPDATE AFTER {prev_label.upper()}]",
        f"It is now {nxt_label}. The following state shifts have ALREADY OCCURRED based on prior decisions — react to these realized conditions rather than speculating from Year 1:",
    ]
    for v in state["variables"]:
        hist = v.get("history") or []
        last = hist[-1] if hist else {}
        val = float(v.get("current_value", 100.0))
        init_v = float(v.get("initial_value", 100.0))
        d = float(last.get("delta", 0.0))
        cum = round(val - init_v, 1)
        d_s = f"{'+' if d > 0 else ''}{d:.1f}"
        c_s = f"{'+' if cum > 0 else ''}{cum:.1f}"
        drv = "; ".join(last.get("drivers") or [])
        lines.append(f"• {v['name']}: {val:.1f} ({d_s} this step, {c_s} vs baseline {init_v:.0f}) — {drv}")
    return "\n".join(lines)


def render_world_state_md(state: Optional[Dict[str, Any]], *, lang: str = "en") -> str:
    """Markdown trajectory table for reports & fact sheets."""
    if not isinstance(state, dict) or not state.get("variables"):
        return ""
    variables = state["variables"]
    first_hist = variables[0].get("history") or []
    if len(first_hist) <= 1:
        return ""

    zh = str(lang or "").lower().startswith("zh")
    cols = [h.get("period_label") or f"R{h.get('round', 0)}" for h in first_hist]
    header = (
        "| 状态变量 | " + " | ".join(cols) + " | 累计变化 |"
        if zh else
        "| World State Variable | " + " | ".join(cols) + " | Net Change |"
    )
    sep = "| :--- | " + " | ".join([":---:"] * len(cols)) + " | :---: |"
    lines = [
        "### 多年度世界状态演化轨迹（Stepped World State Trajectory）" if zh else "### Multi-Year World State Evolution (Stepped State Machine)",
        header,
        sep,
    ]
    for v in variables:
        hist = v.get("history") or []
        vals = [f"{float(h.get('value', 0)):.1f}" for h in hist[:len(cols)]]
        while len(vals) < len(cols):
            vals.append("—")
        init_v = float(v.get("initial_value", 100.0))
        cur_v = float(v.get("current_value", init_v))
        cum = cur_v - init_v
        cum_s = f"{'+' if cum > 0 else ''}{cum:.1f}"
        lines.append(f"| {v['name']} | " + " | ".join(vals) + f" | {cum_s} |")
    return "\n".join(lines)
