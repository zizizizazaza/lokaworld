"""
Deterministic Calculation Ledger for Economic / Social Simulations (P0-1).

Decouples multi-agent debate from financial/macro arithmetic:
  - Agents & calibrated baselines supply ONLY atomic inputs with explicit
    [low, mid, high] intervals and source provenance (round / baseline source).
  - All derived headline totals (net savings, cost offsets, cumulative deltas,
    ratios) are evaluated strictly in Python via a safe AST arithmetic engine
    with proper interval propagation (so subtracting a 70%–140% cost offset
    honestly spans negative to positive net savings instead of fabricating a
    fake point estimate like "67% / $56.2B").
  - Emits both:
      1. Locked prompt table for ReportAgent (so every chapter cites ONLY
         Python-verified figures and ranges)
      2. Collapsible `#### How it's calculated` ledger trace for the final
         report (`<details class="report-calculation">`).
"""

from __future__ import annotations

import ast
import itertools
import json
import math
import operator
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from ..utils.logger import get_logger
    logger = get_logger("mirofish.economic_ledger")
except ImportError:  # pragma: no cover - standalone import
    import logging
    logger = logging.getLogger("mirofish.economic_ledger")


_JSON_OBJ_RE = re.compile(r"\{[\s\S]*\}")
_IDENT_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")

_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: lambda a, b: (a / b) if abs(b) > 1e-12 else 0.0,
    ast.Pow: lambda a, b: (a ** max(-6.0, min(6.0, b))) if (a >= 0 or float(b).is_integer()) else 0.0,
}

_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_SAFE_FUNCS = {
    "min": min,
    "max": max,
    "abs": abs,
    "round": round,
}


def safe_eval_expr(expr: str, env: Dict[str, float]) -> float:
    """Safely evaluate a pure arithmetic expression against numeric `env`."""
    tree = ast.parse(expr.strip(), mode="eval")

    def _eval(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return float(node.value)
        if isinstance(node, ast.Name):
            if node.id not in env:
                raise KeyError(f"Unknown variable: {node.id}")
            return float(env[node.id])
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
            return float(_UNARY_OPS[type(node.op)](_eval(node.operand)))
        if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
            return float(_BIN_OPS[type(node.op)](_eval(node.left), _eval(node.right)))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _SAFE_FUNCS:
            args = [_eval(a) for a in node.args]
            return float(_SAFE_FUNCS[node.func.id](*args))
        raise ValueError(f"Disallowed syntax in ledger expression: {ast.dump(node)}")

    val = _eval(tree)
    if not math.isfinite(val):
        raise ValueError(f"Non-finite result for expression: {expr}")
    return val


def _referenced_vars(expr: str) -> List[str]:
    try:
        tree = ast.parse(expr.strip(), mode="eval")
    except SyntaxError:
        return []
    names: List[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id not in _SAFE_FUNCS and node.id not in names:
            names.append(node.id)
    return names


def _fmt_num(val: float, unit: str = "") -> str:
    if not math.isfinite(val):
        return "—"
    u = (unit or "").strip()
    if u in ("%", "pct", "percent", "pp"):
        return f"{val:.1f}%"
    if abs(val) >= 1e9:
        s = f"{val / 1e9:.2f}B"
    elif abs(val) >= 1e6:
        s = f"{val / 1e6:.2f}M"
    elif abs(val) >= 1000:
        s = f"{val:,.1f}"
    elif abs(val) >= 10:
        s = f"{val:.1f}"
    else:
        s = f"{val:.2f}"
    if u and u not in ("%", "pct", "percent", "pp"):
        if u.startswith("$") or u.startswith("¥") or u.startswith("€"):
            return f"{u[0]}{s}{u[1:]}"
        return f"{s} {u}"
    return s


def _fmt_range(lo: float, mid: float, hi: float, unit: str = "") -> str:
    if abs(hi - lo) < 1e-6:
        return _fmt_num(mid, unit)
    return f"{_fmt_num(mid, unit)} (range {_fmt_num(lo, unit)} to {_fmt_num(hi, unit)})"


def evaluate_ledger(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Deterministically evaluate all formulas in `spec` across [low, mid, high].

    Uses exact corner-point propagation over each formula's referenced variables
    (capped at 8 variables -> 256 corners, instant in Python) so subtractive
    terms (like subtracting a 70%–140% cost offset) yield mathematically exact
    lower and upper bounds.
    """
    raw_inputs = spec.get("inputs") or []
    raw_formulas = spec.get("formulas") or []

    inputs: List[Dict[str, Any]] = []
    bounds: Dict[str, Tuple[float, float, float]] = {}
    mid_env: Dict[str, float] = {}
    labels: Dict[str, str] = {}
    units: Dict[str, str] = {}

    for item in raw_inputs:
        if not isinstance(item, dict):
            continue
        k = str(item.get("key") or "").strip()
        if not _IDENT_RE.match(k):
            continue
        try:
            mid = float(item["mid"])
            lo = float(item.get("low", mid))
            hi = float(item.get("high", mid))
        except (KeyError, TypeError, ValueError):
            continue
        if lo > hi:
            lo, hi = hi, lo
        mid = max(lo, min(hi, mid))
        unit = str(item.get("unit") or "").strip()[:30]
        label = str(item.get("label") or k).strip()[:100]
        entry = {
            "key": k,
            "label": label,
            "unit": unit,
            "low": round(lo, 4),
            "mid": round(mid, 4),
            "high": round(hi, 4),
            "source_round": str(item.get("source_round") or "Baseline / Multi-round").strip()[:60],
            "source": str(item.get("source") or "Simulation & baseline calibration").strip()[:100],
        }
        inputs.append(entry)
        bounds[k] = (lo, mid, hi)
        mid_env[k] = mid
        labels[k] = label
        units[k] = unit

    computed: List[Dict[str, Any]] = []
    skipped_formulas: List[str] = []

    for f in raw_formulas:
        if not isinstance(f, dict):
            continue
        k = str(f.get("key") or "").strip()
        expr = str(f.get("expr") or "").strip()
        if not _IDENT_RE.match(k) or not expr:
            continue
        refs = _referenced_vars(expr)
        if any(r not in mid_env for r in refs):
            skipped_formulas.append(f"{k}: missing input(s) {[r for r in refs if r not in mid_env]}")
            continue
        try:
            mid_val = safe_eval_expr(expr, mid_env)
        except Exception as exc:
            skipped_formulas.append(f"{k}: {exc}")
            continue

        # Exact interval propagation over corner combinations of referenced inputs
        varying = [r for r in refs if abs(bounds[r][2] - bounds[r][0]) > 1e-9]
        vals = [mid_val]
        if varying and len(varying) <= 8:
            for combo in itertools.product(*[(bounds[r][0], bounds[r][2]) for r in varying]):
                env_c = dict(mid_env)
                for r, cv in zip(varying, combo):
                    env_c[r] = cv
                try:
                    vals.append(safe_eval_expr(expr, env_c))
                except Exception:
                    pass
        elif varying:
            # For >8 varying vars, evaluate all-low, all-high, and one-at-a-time extremes
            for mode in (0, 2):
                env_c = {r: bounds[r][mode] for r in mid_env}
                try:
                    vals.append(safe_eval_expr(expr, env_c))
                except Exception:
                    pass
            for r in varying:
                for mode in (0, 2):
                    env_c = dict(mid_env)
                    env_c[r] = bounds[r][mode]
                    try:
                        vals.append(safe_eval_expr(expr, env_c))
                    except Exception:
                        pass

        lo_val = min(vals)
        hi_val = max(vals)
        unit = str(f.get("unit") or "").strip()[:30]
        label = str(f.get("label") or k).strip()[:100]

        # Build human-readable substituted formula using central values
        substituted = expr
        for r in sorted(refs, key=len, reverse=True):
            substituted = re.sub(rf"\b{re.escape(r)}\b", _fmt_num(mid_env[r], units.get(r, "")), substituted)

        computed.append({
            "key": k,
            "label": label,
            "expr": expr,
            "substituted": substituted,
            "unit": unit,
            "low": round(lo_val, 4),
            "mid": round(mid_val, 4),
            "high": round(hi_val, 4),
            "formatted": _fmt_range(lo_val, mid_val, hi_val, unit),
            "note": str(f.get("note") or "").strip()[:180],
            "refs": refs,
        })
        # Feed computed result forward so downstream formulas can chain cleanly
        bounds[k] = (lo_val, mid_val, hi_val)
        mid_env[k] = mid_val
        labels[k] = label
        units[k] = unit

    return {
        "title": str(spec.get("title") or "Deterministic Calculation Ledger").strip()[:120],
        "inputs": inputs,
        "computed": computed,
        "skipped_formulas": skipped_formulas,
        "verified": bool(computed) and audit_ledger_consistency({"inputs": inputs, "computed": computed}),
    }


def audit_ledger_consistency(evaluated: Dict[str, Any]) -> bool:
    """Verify every computed formula reproduces its stored `mid` identically."""
    env = {i["key"]: float(i["mid"]) for i in (evaluated.get("inputs") or [])}
    for c in (evaluated.get("computed") or []):
        try:
            recalc = safe_eval_expr(c["expr"], env)
        except Exception:
            return False
        if abs(recalc - float(c["mid"])) > max(1e-3, abs(recalc) * 1e-4):
            return False
        if float(c["low"]) - 1e-3 > float(c["mid"]) or float(c["mid"]) > float(c["high"]) + 1e-3:
            return False
        env[c["key"]] = float(c["mid"])
    return True


_LEDGER_SYSTEM = """\
You are a quantitative financial & economic modeler building a DETERMINISTIC
CALCULATION LEDGER so that a multi-agent simulation report NEVER invents
contradictory point estimates.

CRITICAL RULE:
- DO NOT do the final arithmetic yourself. Output ONLY:
  1. `inputs`: 4 to 9 atomic numeric parameters with realistic [low, mid, high]
     ranges grounded in the provided baseline anchors, world state trajectory,
     and simulated agent estimates (name which round / source each came from).
  2. `formulas`: 3 to 6 ordered pure-arithmetic Python expressions (`+ - * /`)
     referencing ONLY earlier `inputs` or earlier `formulas` keys.
- Use simple snake_case keys (e.g., `gross_payroll_base`, `freeze_share`,
  `retention_premium_rate`, `ai_token_cost_rate`, `review_overhead_rate`).
- Express rates as decimals (e.g. 0.15 for 15%) when multiplying against dollar
  bases, and multiply by 100 in a separate percentage formula if displaying `%`.
- If agent departments disagree widely (e.g., CFO vs Finance vs SRE), reflect
  that HONESTLY in `[low, high]` on the atomic input rather than collapsing it
  into a fake narrow number.
- Write all `title`, `label`, `note`, `source`, and `source_round` strings in
  ENGLISH to match the English Economic report body (even if the user scenario
  was asked in Chinese or another language).

Return ONLY valid JSON:
{
  "title": "<concise ledger title>",
  "inputs": [
    {"key": "base_cost", "label": "Annual base payroll", "unit": "$B", "low": 210, "mid": 239, "high": 265, "source_round": "Baseline (2025)", "source": "Calibrated baseline"}
  ],
  "formulas": [
    {"key": "gross_savings", "label": "Gross headline payroll savings", "expr": "base_cost * freeze_share", "unit": "$B", "note": "Before second-order cost offsets"}
  ]
}
"""


def build_fallback_ledger(
    world_state: Optional[Dict[str, Any]] = None,
    fact_sheet: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Zero-LLM deterministic ledger derived from world_state trajectory or fact_sheet."""
    inputs: List[Dict[str, Any]] = []
    formulas: List[Dict[str, Any]] = []

    if isinstance(world_state, dict) and world_state.get("variables"):
        for v in (world_state.get("variables") or [])[:5]:
            vid = re.sub(r"[^a-zA-Z0-9_]", "_", str(v.get("id") or "var"))
            if not _IDENT_RE.match(vid):
                vid = f"v_{vid}"
            init_v = float(v.get("initial_value", 100.0))
            cur_v = float(v.get("current_value", init_v))
            spread = max(3.0, abs(cur_v - init_v) * 0.25)
            inputs.append({
                "key": f"{vid}_end",
                "label": f"{v.get('name', vid)} (End-of-Horizon)",
                "unit": "index",
                "low": round(cur_v - spread, 1),
                "mid": round(cur_v, 1),
                "high": round(cur_v + spread, 1),
                "source_round": f"Round 1–{world_state.get('current_round', 1)}",
                "source": "Stepped World State Machine",
            })
            formulas.append({
                "key": f"{vid}_net_shift_pct",
                "label": f"{v.get('name', vid)} Net Shift vs. Baseline",
                "expr": f"({vid}_end - {init_v}) / {init_v} * 100",
                "unit": "%",
                "note": f"Measured against baseline index {init_v:.0f}",
            })
        if len(inputs) >= 2:
            avg_terms = " + ".join(f"abs({f['key']})" for f in formulas)
            formulas.append({
                "key": "mean_structural_shift_pct",
                "label": "Mean Structural State Shift Magnitude",
                "expr": f"({avg_terms}) / {len(formulas)}",
                "unit": "%",
                "note": "Average absolute displacement across tracked world state variables",
            })
    elif isinstance(fact_sheet, dict) and fact_sheet.get("headline_figures"):
        for i, hf in enumerate((fact_sheet.get("headline_figures") or [])[:4]):
            if not isinstance(hf, dict):
                continue
            try:
                val = float(hf.get("value"))
            except (TypeError, ValueError):
                continue
            lo = float(hf.get("low", val * 0.85))
            hi = float(hf.get("high", val * 1.15))
            k = f"metric_{i + 1}"
            inputs.append({
                "key": k,
                "label": str(hf.get("label") or hf.get("key") or k)[:80],
                "unit": str(hf.get("unit") or ""),
                "low": lo,
                "mid": val,
                "high": hi,
                "source_round": "Fact Sheet",
                "source": str(hf.get("source") or "Simulation"),
            })
        if len(inputs) >= 2:
            formulas.append({
                "key": "headline_spread_ratio",
                "label": f"{inputs[0]['label']} vs. {inputs[1]['label']} Ratio",
                "expr": "metric_1 / metric_2",
                "unit": "x",
                "note": "Deterministic ratio cross-check",
            })

    return evaluate_ledger({
        "title": "Deterministic Simulation State Ledger",
        "inputs": inputs,
        "formulas": formulas,
    })


def build_economic_ledger(
    llm: Any,
    requirement: str,
    *,
    fact_sheet: Optional[Dict[str, Any]] = None,
    world_state: Optional[Dict[str, Any]] = None,
    baseline_anchors: Optional[Dict[str, Any]] = None,
    unit_estimates: Optional[str] = None,
    complete_fn: Optional[Callable[[str, str], str]] = None,
) -> Dict[str, Any]:
    """Extract atomic parameters + symbolic formulas, then evaluate deterministically in Python."""
    caller = complete_fn
    if caller is None and llm is not None:
        def _call_llm(sys_p: str, usr_p: str) -> str:
            if hasattr(llm, "chat"):
                return llm.chat(
                    messages=[
                        {"role": "system", "content": sys_p},
                        {"role": "user", "content": usr_p},
                    ],
                    temperature=0.15,
                    max_tokens=2000,
                )
            if callable(llm):
                return llm(sys_p, usr_p)
            return ""
        caller = _call_llm

    if caller is not None:
        try:
            ctx_parts = [f"SCENARIO: {requirement}"]
            if baseline_anchors:
                ctx_parts.append(
                    "CALIBRATED REAL-WORLD BASELINE ANCHORS:\n"
                    + json.dumps(baseline_anchors.get("anchors") or [], ensure_ascii=False)[:1800]
                )
                if baseline_anchors.get("capability_decompositions"):
                    ctx_parts.append(
                        "SUB-DIMENSION DECOMPOSITIONS:\n"
                        + json.dumps(baseline_anchors["capability_decompositions"], ensure_ascii=False)[:1200]
                    )
            if world_state and world_state.get("variables"):
                compact_ws = [
                    {
                        "id": v["id"],
                        "name": v["name"],
                        "initial": v.get("initial_value"),
                        "final": v.get("current_value"),
                        "history": [
                            {"period": h.get("period_label"), "value": h.get("value"), "delta": h.get("delta")}
                            for h in (v.get("history") or [])
                        ],
                    }
                    for v in world_state["variables"]
                ]
                ctx_parts.append("STEPPED WORLD STATE TRAJECTORY:\n" + json.dumps(compact_ws, ensure_ascii=False)[:2000])
            if unit_estimates:
                ctx_parts.append(f"SIMULATED UNIT ESTIMATES:\n{str(unit_estimates)[:2000]}")
            if fact_sheet:
                ctx_parts.append(
                    "INITIAL FACT SHEET HEADLINES:\n"
                    + json.dumps(fact_sheet.get("headline_figures") or [], ensure_ascii=False)[:1200]
                )

            raw = caller(_LEDGER_SYSTEM, "\n\n".join(ctx_parts))
            m = _JSON_OBJ_RE.search(raw or "")
            if m:
                spec = json.loads(m.group(0))
                evaluated = evaluate_ledger(spec)
                if evaluated.get("computed") and evaluated.get("verified"):
                    return evaluated
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"economic_ledger LLM extraction failed, using fallback: {exc}")

    return build_fallback_ledger(world_state=world_state, fact_sheet=fact_sheet)


def render_ledger_for_prompt(ledger: Optional[Dict[str, Any]]) -> str:
    """Locked deterministic numbers block injected into ReportAgent prompts."""
    if not isinstance(ledger, dict) or not ledger.get("computed"):
        return ""
    lines = [
        "=== DETERMINISTIC CALCULATION LEDGER (PYTHON-COMPUTED — MANDATORY SOURCE OF TRUTH) ===",
        "Every headline financial/macro figure below was computed deterministically in Python from",
        "explicit atomic parameter ranges. You MUST cite these exact central figures AND ranges",
        "and NEVER invent conflicting point estimates that contradict the component sums:",
    ]
    for c in ledger["computed"]:
        lines.append(f"• {c['label']}: {c['formatted']}   [formula: {c['key']} = {c['expr']}  =>  {c['substituted']}]")
    lines.append("Atomic Inputs:")
    for inp in (ledger.get("inputs") or []):
        lines.append(
            f"  - {inp['key']} ({inp['label']}): {_fmt_range(inp['low'], inp['mid'], inp['high'], inp['unit'])} "
            f"[{inp['source_round']} · {inp['source']}]"
        )
    return "\n".join(lines)


def render_how_its_calculated_md(ledger: Optional[Dict[str, Any]], *, lang: str = "en") -> str:
    """Collapsible `#### How it's calculated` Markdown block (auto-folded by data_adapter.py)."""
    if not isinstance(ledger, dict) or not ledger.get("computed"):
        return ""
    zh = str(lang or "").lower().startswith("zh")
    lines: List[str] = []
    lines.append("#### 账本溯源（How it's calculated）" if zh else "#### How it's calculated (Deterministic Calculation Ledger)")
    lines.append("")
    if zh:
        lines.append("所有核心宏观/财务汇总指标均由 **Python 确定性账本引擎** 按显式公式与区间端点传播算出（非大模型口头估算），保证分项与合计数 100% 数学自洽：")
        lines.append("")
        lines.append("| 核心指标 | 显式公式 | 基准代入 | 计算结果（含区间） |")
        lines.append("| :--- | :--- | :--- | :--- |")
    else:
        lines.append("All headline totals below are computed deterministically in Python from explicit formulas and interval propagation (never LLM-stitched estimates), guaranteeing 100% arithmetic consistency:")
        lines.append("")
        lines.append("| Headline Metric | Explicit Formula | Central Substitution | Computed Result (with Range) |")
        lines.append("| :--- | :--- | :--- | :--- |")

    for c in ledger["computed"]:
        lines.append(f"| {c['label']} | `{c['key']} = {c['expr']}` | `{c['substituted']}` | **{c['formatted']}** |")

    if ledger.get("inputs"):
        lines.append("")
        if zh:
            lines.append("**原子参数输入与来源轮次**")
            lines.append("| 参数 | 下界 (Low) | 基准 (Mid) | 上界 (High) | 来源轮次 / 锚点 |")
            lines.append("| :--- | :---: | :---: | :---: | :--- |")
        else:
            lines.append("**Atomic Parameter Inputs & Provenance**")
            lines.append("| Parameter | Low | Central | High | Source Round / Anchor |")
            lines.append("| :--- | :---: | :---: | :---: | :--- |")
        for inp in ledger["inputs"]:
            u = inp.get("unit", "")
            src = f"{inp.get('source_round', '—')} · {inp.get('source', '—')}"
            lines.append(
                f"| `{inp['key']}` ({inp['label']}) | {_fmt_num(inp['low'], u)} | {_fmt_num(inp['mid'], u)} | {_fmt_num(inp['high'], u)} | {src} |"
            )

    return "\n".join(lines)
