"""3-Stage Single-Truth-Ledger Engine for Loka World 2.0 (content_version=4).

Lean zero-dependency pipeline:
  Stage 1 (Parallel): Proponent Analyst + Independent Critic (blind to each other)
  Stage 2 (Single):   Synthesizer -> verified Single Truth Ledger (AST math check)
  Stage 3 (Parallel): Editorial Writer (report6 + article + copy) + Roundtable Writer
"""
from __future__ import annotations

import ast
import hashlib
import json
import math
import operator
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

LlmFn = Callable[[str, str], str]
_REPO_ROOT = Path(__file__).resolve().parents[3]
_VERDICT_TYPES = ("compare", "delta", "forecast", "probability")
_CONFIDENCE_BASES = ("verified_math", "observed_benchmark", "conditional_estimate")
_PROB_RE = re.compile(
    r"胜率|成功率|概率|留存率|存活率|通过率|转化率|达标率|\b(?:win[- ]?rate|probability|chance|odds|(?:survival|retention|conversion) rate)\b", re.I
)
_DELTA_RE = re.compile(
    r"变动|变化|增幅|降幅|下降|上升|涨跌|净优势|差额|时薪|\b(?:delta|change|shift|drop|decline|increase|decrease|net advantage|diff)\b", re.I
)
_NEG_PCT_RE = re.compile(r"(?<![A-Za-z0-9.])([-−]\s*\d+(?:\.\d+)?\s*[%％])")
_LAZY_STAT_RE = re.compile(r"待验证|未评估|无法判断|暂无法|数据不足|\b(?:unrated|tbd|n/?a|pending|insufficient)\b", re.I)
_BANNED = (
    "重点盯紧剪刀差", "本报告基于IO/CGE", "基于IO/CGE", "IO/CGE", "IO、CGE",
    "极端护盘", "压力指数", "拐点轮次", "缓冲强度", "溢出效应降低", "溢出效应",
    "中等对冲", "无干预基准", "权衡成本", "剪刀差",
    "buffer intensity", "pressure index", "inflection round", "liquidity buffer",
)


# ---------------------------------------------------------------------------
# 1. Zero-Dependency OpenAI-Compatible LLM Caller & JSON Extractor
# ---------------------------------------------------------------------------

def _read_dotenv(env_path: Optional[Path] = None) -> Dict[str, str]:
    for p in ([env_path] if env_path else [_REPO_ROOT / ".env", Path.cwd() / ".env"]):
        if not p or not p.is_file():
            continue
        out: Dict[str, str] = {}
        try:
            for raw in p.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = raw.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    k = k.strip().removeprefix("export ").strip()
                    if k and k not in out:
                        out[k] = v.strip().strip('"').strip("'")
        except OSError:
            continue
        if out:
            return out
    return {}


def make_truth_llm_fn(
    *, api_key: Optional[str] = None, base_url: Optional[str] = None, model: Optional[str] = None,
    temperature: float = 0.25, max_tokens: int = 8192, timeout: float = 90.0, env_path: Optional[Path] = None,
) -> LlmFn:
    """Create a zero-dependency OpenAI-compatible chat completion caller via urllib."""
    dotenv = _read_dotenv(env_path)

    def _cfg(*keys: str, default: str = "") -> str:
        for src in (os.environ, dotenv):
            for k in keys:
                if (src.get(k) or "").strip():
                    return src[k].strip()
        return default

    key = (api_key or "").strip() or _cfg("LLM_API_KEY", "LLM_POOL_DEEPSEEK_A_KEY")
    base = (base_url or "").strip() or _cfg("LLM_BASE_URL", "LLM_POOL_DEEPSEEK_A_URL", default="https://api.deepseek.com")
    mdl = (model or "").strip() or _cfg("LLM_MODEL_NAME", "LLM_POOL_DEEPSEEK_A_MODEL", default="deepseek-v4-flash")
    thinking = _cfg("LLM_THINKING", default="auto").lower()
    if not key:
        raise RuntimeError("Missing LLM_API_KEY / LLM_POOL_DEEPSEEK_A_KEY")
    endpoint = base.rstrip("/")
    endpoint = endpoint if endpoint.endswith("/chat/completions") else f"{endpoint}/chat/completions"

    def _call(system: str, user: str) -> str:
        payload: Dict[str, Any] = {
            "model": mdl, "temperature": temperature, "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        if "strict json" in system.lower():
            payload["response_format"] = {"type": "json_object"}
        if thinking == "disabled" or (thinking == "auto" and "deepseek" in endpoint.lower()):
            payload["thinking"] = {"type": "disabled"}

        def _send(body_obj: Dict[str, Any]) -> Dict[str, Any]:
            req = urllib.request.Request(
                endpoint, data=json.dumps(body_obj, ensure_ascii=False).encode("utf-8"), method="POST",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json", "Accept": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8", errors="replace"))

        try:
            body = _send(payload)
        except urllib.error.HTTPError as exc:
            err_txt = exc.read().decode("utf-8", errors="replace")[:240]
            if exc.code == 400 and "response_format" in payload and "response_format" in err_txt.lower():
                fallback_payload = {k: v for k, v in payload.items() if k != "response_format"}
                try:
                    body = _send(fallback_payload)
                except urllib.error.HTTPError as exc2:
                    raise RuntimeError(f"LLM HTTP {exc2.code}: {exc2.read().decode('utf-8', errors='replace')[:240]}") from exc2
            else:
                raise RuntimeError(f"LLM HTTP {exc.code}: {err_txt}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"LLM request failed: {exc.reason}") from exc
        choices = body.get("choices") or []
        content = ((choices[0].get("message") or {}).get("content") or "") if choices else ""
        return re.sub(r"<think>[\s\S]*?</think>", "", str(content)).strip()

    return _call


def _extract_json(raw: str) -> Dict[str, Any]:
    if not isinstance(raw, str) or not raw.strip():
        return {}
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", re.sub(r"<think>[\s\S]*?</think>", "", raw).strip(), flags=re.I).strip()
    span = text[text.find("{") : text.rfind("}") + 1] if "{" in text and "}" in text else ""
    for candidate in (text, span):
        if candidate:
            try:
                obj = json.loads(candidate)
                if isinstance(obj, dict):
                    return obj
            except Exception:
                pass
    return {}


# ---------------------------------------------------------------------------
# 2. Safe Deterministic AST Arithmetic Evaluator
# ---------------------------------------------------------------------------

_BIN_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow,
}
_UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_SAFE_FUNCS = {"min", "max", "round", "abs", "sum", "pow", "sqrt", "log", "log10"}


def safe_eval_arithmetic(expr: str, variables: Optional[Dict[str, float]] = None) -> float:
    """Safely evaluate pure arithmetic via strict AST whitelist (zero eval())."""
    if not isinstance(expr, str) or not expr.strip() or len(expr) > 512:
        raise ValueError("Invalid or oversized arithmetic expression")
    env: Dict[str, float] = {}
    for k, v in (variables or {}).items():
        if not isinstance(k, str) or isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ValueError(f"Invalid numeric variable: {k!r}")
        env[k] = float(v)
    try:
        tree = ast.parse(expr.strip(), mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"Syntax error: {exc}") from exc
    if sum(1 for _ in ast.walk(tree)) > 200:
        raise ValueError("Expression AST exceeds safety limit")

    def _pow(base: float, exp: float) -> float:
        if abs(exp) > 600 or (abs(base) >= 2.0 and abs(exp) > 100) or (abs(base) > 1e9 and abs(exp) > 10):
            raise ValueError("Exponent out of safe bounds")
        if base < 0 and exp != int(exp):
            raise ValueError("Complex exponentiation is not allowed")
        try:
            res = base ** exp
        except OverflowError as exc:
            raise ValueError("Power result overflow") from exc
        if isinstance(res, complex) or not math.isfinite(res) or abs(res) > 1e18:
            raise ValueError("Power result overflow or non-finite")
        return float(res)

    def _call_fn(fn: str, args: List[Any]) -> float:
        if not args:
            raise ValueError(f"{fn}() requires arguments")
        if fn == "abs" and len(args) == 1 and isinstance(args[0], float):
            return abs(args[0])
        if fn == "sqrt" and len(args) == 1 and isinstance(args[0], float):
            if args[0] < 0:
                raise ValueError("sqrt() domain error")
            return float(math.sqrt(args[0]))
        if fn == "log10" and len(args) == 1 and isinstance(args[0], float):
            if args[0] <= 0:
                raise ValueError("log10() domain error")
            return float(math.log10(args[0]))
        if fn == "log" and isinstance(args[0], float):
            if args[0] <= 0:
                raise ValueError("log() domain error")
            if len(args) == 1:
                return float(math.log(args[0]))
            if len(args) == 2 and isinstance(args[1], float) and args[1] > 0 and args[1] != 1.0:
                return float(math.log(args[0], args[1]))
        if fn == "pow" and len(args) == 2 and all(isinstance(a, float) for a in args):
            return _pow(args[0], args[1])
        if fn == "round" and isinstance(args[0], float):
            if len(args) == 1:
                return float(round(args[0]))
            if len(args) == 2 and isinstance(args[1], float) and args[1] == int(args[1]) and abs(args[1]) <= 12:
                return float(round(args[0], int(args[1])))
        if fn == "sum":
            if len(args) == 1 and isinstance(args[0], list):
                return float(sum(args[0]))
            if len(args) == 2 and isinstance(args[0], list) and isinstance(args[1], float):
                return float(sum(args[0], args[1]))
            if all(isinstance(a, float) for a in args):
                return float(sum(args))
        if fn in ("min", "max"):
            flat = args[0] if (len(args) == 1 and isinstance(args[0], list)) else args
            if flat and all(isinstance(x, float) for x in flat):
                return float(min(flat) if fn == "min" else max(flat))
        raise ValueError(f"Invalid {fn}() arguments")

    def _eval(node: ast.AST, depth: int = 0) -> Any:
        if depth > 32:
            raise ValueError("Expression nesting too deep")
        if isinstance(node, ast.Expression):
            return _eval(node.body, depth + 1)
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
                raise ValueError("Only numeric constants are allowed")
            return float(node.value)
        if isinstance(node, ast.Name):
            if node.id not in env:
                raise ValueError(f"Unknown variable: {node.id}")
            return env[node.id]
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
            val = _eval(node.operand, depth + 1)
            if not isinstance(val, float):
                raise ValueError("Unary operand must be numeric")
            return float(_UNARY_OPS[type(node.op)](val))
        if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
            left, right = _eval(node.left, depth + 1), _eval(node.right, depth + 1)
            if not (isinstance(left, float) and isinstance(right, float)):
                raise ValueError("Binary operands must be numeric")
            if isinstance(node.op, ast.Pow):
                return _pow(left, right)
            if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) and right == 0:
                raise ValueError("Division by zero")
            return float(_BIN_OPS[type(node.op)](left, right))
        if isinstance(node, (ast.List, ast.Tuple)):
            vals = [_eval(e, depth + 1) for e in node.elts]
            if not all(isinstance(v, float) for v in vals):
                raise ValueError("Sequence elements must be numeric")
            return vals
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in _SAFE_FUNCS or node.keywords:
                raise ValueError("Disallowed function call")
            # Safe bounded sum(<expr> for <var> in range(start?, stop)) for geometric / cashflow series
            if node.func.id == "sum" and len(node.args) == 1 and isinstance(node.args[0], ast.GeneratorExp):
                gen = node.args[0]
                if len(gen.generators) != 1 or gen.generators[0].ifs or gen.generators[0].is_async:
                    raise ValueError("Unsupported generator expression")
                comp = gen.generators[0]
                if not isinstance(comp.target, ast.Name):
                    raise ValueError("Unsupported generator target")
                if not (isinstance(comp.iter, ast.Call) and isinstance(comp.iter.func, ast.Name)
                        and comp.iter.func.id == "range" and not comp.iter.keywords and len(comp.iter.args) in (1, 2)):
                    raise ValueError("Generator must iterate over bounded range()")
                r_args = [_eval(a, depth + 1) for a in comp.iter.args]
                if not all(isinstance(x, float) and x == int(x) for x in r_args):
                    raise ValueError("range() bounds must be integers")
                start_i, stop_i = (0, int(r_args[0])) if len(r_args) == 1 else (int(r_args[0]), int(r_args[1]))
                if stop_i - start_i < 0 or stop_i - start_i > 120:
                    raise ValueError("range() size out of safe bounds")
                var_name, prev_had, prev_val = comp.target.id, comp.target.id in env, env.get(comp.target.id)
                total = 0.0
                try:
                    for idx in range(start_i, stop_i):
                        env[var_name] = float(idx)
                        item_val = _eval(gen.elt, depth + 1)
                        if not isinstance(item_val, float):
                            raise ValueError("Generator element must be numeric")
                        total += item_val
                finally:
                    if prev_had and prev_val is not None:
                        env[var_name] = prev_val
                    else:
                        env.pop(var_name, None)
                return float(total)
            return _call_fn(node.func.id, [_eval(a, depth + 1) for a in node.args])
        raise ValueError(f"Disallowed AST node: {type(node).__name__}")

    result = _eval(tree)
    if not isinstance(result, float) or not math.isfinite(result) or abs(result) > 1e18:
        raise ValueError("Non-finite or out-of-range result")
    return result


# ---------------------------------------------------------------------------
# 3. Lightweight Best-Effort Web Evidence Helper
# ---------------------------------------------------------------------------

def _sanitize_sources(items: Optional[List[Dict[str, Any]]], limit: int = 5) -> List[Dict[str, str]]:
    out, seen = [], set()
    for item in items or []:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "").strip()
        try:
            p = urllib.parse.urlsplit(url)
            if p.scheme not in ("http", "https") or not p.hostname or url in seen:
                continue
        except ValueError:
            continue
        seen.add(url)
        out.append({
            "title": re.sub(r"\s+", " ", str(item.get("title") or p.hostname)).strip()[:140],
            "url": url,
            "snippet": re.sub(r"\s+", " ", str(item.get("snippet") or item.get("content") or "")).strip()[:280],
        })
        if len(out) >= limit:
            break
    return out


_QUERY_PLAN_SYS = (
    "You are a factual search query planner. Given a user question and current_date, output ONE STRICT JSON object "
    '{"queries": [...]}.\n'
    "Rules:\n"
    "- If the question is a purely self-contained arithmetic/scheduling/inventory puzzle where ALL numbers are already "
    "in the prompt and no external real-world statistics or institutional rules are needed, return {\"queries\": []}.\n"
    "- Otherwise, output 1 to 2 concise, authoritative web search queries (<=100 chars each) to fetch real-world "
    "official statistics, regulatory rules, or market benchmarks for the EXACT geography and time window (include the "
    "relevant year from current_date and use English or the target region's official language when querying "
    "international/non-Chinese topics)."
)


def _plan_search_queries(
    question: str,
    *,
    current_date: str = "",
    query_llm_fn: Optional[LlmFn] = None,
) -> Optional[List[str]]:
    """Use a fast tiny LLM call to craft 0-2 domain-accurate search queries; returns None on fallback."""
    if not question.strip():
        return []
    caller = query_llm_fn
    if caller is None:
        try:
            caller = make_truth_llm_fn(temperature=0.0, max_tokens=140, timeout=8.0)
        except Exception:
            return None
    try:
        raw = caller(
            _QUERY_PLAN_SYS,
            json.dumps({"question": question[:400], "current_date": current_date}, ensure_ascii=False),
        )
        obj = _extract_json(raw)
        if isinstance(obj, dict) and isinstance(obj.get("queries"), list):
            return [str(q).strip()[:110] for q in obj["queries"] if isinstance(q, str) and q.strip()][:2]
    except Exception:
        return None
    return None


def fetch_light_web_context(
    question: str, *, blueprint: Optional[Dict[str, Any]] = None,
    queries: Optional[List[str]] = None, max_results: int = 5,
    current_date: str = "", query_llm_fn: Optional[LlmFn] = None,
    use_query_planner: bool = False,
) -> List[Dict[str, str]]:
    """Optional best-effort web search (0-2 concise queries, <= 5 short records)."""
    if os.environ.get("LOKA_V2_SEARCH_LIMIT", "").strip() == "0":
        return []
    try:
        try:
            from . import web_search as ws  # type: ignore[import-not-found]
        except Exception:
            from app.services import web_search as ws  # type: ignore[import-not-found]
        if not ws.is_configured():
            return []
    except Exception:
        return []

    q_list = [q.strip()[:110] for q in (queries or []) if isinstance(q, str) and q.strip()][:2]
    if not q_list and question.strip():
        planned = (
            _plan_search_queries(question, current_date=current_date, query_llm_fn=query_llm_fn)
            if (use_query_planner or query_llm_fn is not None) else None
        )
        if planned is not None:
            q_list = planned
        else:
            q_list.append(re.sub(r"\s+", " ", question).strip()[:110])
    if not q_list:
        return []
    raw_items: List[Dict[str, Any]] = []
    for q in q_list[:2]:
        try:
            raw_items.extend((ws.search(q, max_results=3, timeout=10.0, stage="v2") or {}).get("results") or [])
        except Exception:
            continue
    return _sanitize_sources(raw_items, limit=min(5, max(1, int(max_results))))


# ---------------------------------------------------------------------------
# 4. Stage Prompts & Normalization / Guardrails
# ---------------------------------------------------------------------------

_PROPONENT_SYS = (
    "You are the Primary Analyst (Proponent). Write in the language specified by ctx.lang (Chinese if 'zh', English if 'en'). "
    "ALWAYS anchor time windows on ctx.current_date (check real seasonality, calendar months, and upcoming policy dates — "
    "never extrapolate peak-season evidence blindly onto an off-season window without flagging the mismatch). "
    "Using the question, user Blueprint (exact numbers, horizons, levers, judging rule), doc excerpts, and web sources: "
    "(1) FIRST show explicit step-by-step formulas and exact arithmetic for every option/scenario (e.g. geometric retention sums, "
    "mortgage/compounding math, monthly unit economics, breakeven, or labor-supply elasticity); "
    "(2) THEN state a clear primary path & ranking consistent with your exact arithmetic. "
    "Tag EVERY key input honestly as [user], [web], or [estimate]; NEVER state an unverified memorized percentage/penetration rate as official fact. "
    "Concise: <=450 words (~650 Chinese chars)."
)
_CRITIC_SYS = (
    "You are an Independent Critic working BLIND to the Proponent. Write in the language specified by ctx.lang "
    "(Chinese if 'zh', English if 'en'). Check ctx.current_date for seasonality/calendar-window traps and verify whether "
    "cited evidence actually matches the forecast window and real institutional rules. Challenge hidden costs, second-order "
    "friction, overlapping/non-exclusive group classifications, liquidity/survival risk, and opportunity cost. Give 3 exact "
    "numerical breakpoints that would flip the verdict. Tag inputs [user], [web], or [estimate]; NEVER invent fake official stats. "
    "Concise: <=450 words (~650 Chinese chars)."
)
_SYNTHESIZER_SYS = (
    "You are the Single-Truth-Ledger Synthesizer. Combine question, Blueprint, web sources, Proponent memo, and Critic "
    "memo into ONE STRICT JSON object (no markdown fences) in the user's primary language (ctx.lang; e.g. Chinese for 'zh') "
    "with these EXACT keys:\n"
    "- verdict_type: 'compare' | 'delta' | 'forecast' | 'probability'\n"
    "- title: clear, self-contained decision title (16-38 Chinese chars or 36-78 English chars) that keeps the key context/constraints so a reader immediately understands the exact question — NEVER cryptic shorthand and do NOT stuff the final answer into the title!\n"
    "- headline_stat: SHORT punchy poster verdict (<=22 chars, MUST include unit/winner, e.g. 'SMB定制 · +$10.5K', "
    "'付费墙多收 $14,665', '租房+定投 +¥28万', '上门喂猫 · 90%保本', '骑手时薪 -12%'). NEVER a long sentence!\n"
    "- metric_label: concise name of the judging metric (<=24 chars)\n"
    "- tone: 'blue' | 'neg'\n"
    "- confidence_basis: 'verified_math' | 'observed_benchmark' | 'conditional_estimate'\n"
    "- executive_verdict: 2 crisp plain-human sentences directly answering EVERY sub-question the user asked with exact numbers and core tradeoff (use normal clock times like '19:08', never raw minutes-since-midnight or code)\n"
    "- title_en, headline_stat_en (<=28 chars), metric_label_en, executive_verdict_en: concise English equivalents\n"
    "- calculations: 3-8 items [{label, expr, unit, variables?}] using PURE Python arithmetic (+,-,*,/,**,min,max,round,sum,sqrt,log,log10) "
    "covering EVERY option's exact total AND exact difference/change. When unit is '%', ALWAYS multiply ratios by 100 in expr "
    "(e.g. '300/2000*100', NEVER '300/2000'). Compute these accurately FIRST and make sure headline_stat, executive_verdict, and bars match them 100%!\n"
    "- assumptions: 4-7 items [{label, value, source:'user'|'web'|'estimate'}]\n"
    "- bars: 2-4 items [{label, val, pct, tone}]. For 'compare', bars MUST compare ONLY candidate options (never ad channels), "
    "and each bar MUST show that specific option's OWN distinct outcome matching `calculations` 100% (NEVER duplicate the same value across bars, "
    "and NEVER display a range in `bars` that contradicts or excludes the calculated figure in `calculations`!). "
    "val MUST include currency or unit (e.g. '$40,765', '$26,100', '¥135万', '-12%', '90%'), NEVER bare digits! pct is 10-100 visual width.\n"
    "- causal_steps: 4 items [{k:'01'..'04', title, desc}]\n"
    "- stakeholders: 2-5 items [{name, weight_pct, role, behavior, constraints}] matching ONLY the real, non-overlapping parties in this question "
    "(weight_pct represents simulation focus/sample weight summing to 100 — do NOT pretend sample weights are real-world population shares unless backed by [web]).\n"
    "- flip_thresholds: 3 items [{condition, outcome}] with concrete numbers 100% consistent with `sensitivity` and `calculations`\n"
    "- sensitivity_axis: REAL key variable of THIS question (e.g. '月续费率'/'房价年涨幅'/'单程通勤时间'), NEVER generic jargon\n"
    "- sensitivity: 5 items [{axis_value, pct, val, expr?, unit?, note}] where axis_value is the human-readable level WITH real unit "
    "(e.g. '55分钟', '6 MWh', '70%'), pct is an integer 0-100, and when computable include pure-Python `expr` + `unit` so Python AST verifies every slider point! "
    "All 5 points MUST strictly agree with `calculations`, `headline_stat`, and `flip_thresholds` (NEVER contradict prose thresholds!).\n"
    "- action_plan: 3 PLAIN STRINGS (NOT objects!) for concrete actions the user can execute this week\n"
    "- sources: [{title, url}] ONLY include URLs from web_sources that are DIRECTLY relevant and actually used for THIS question; output [] if web_sources is empty OR irrelevant (e.g. off-topic software docs on a personal math/scheduling question)!\n"
    "HARD RULES: NEVER negative probability/win-rate; NEVER '待验证'/'Unrated' when conditional math/range is possible; "
    "ZERO banned jargon ('压力指数','极端护盘','拐点轮次','剪刀差','溢出效应','中等对冲','无干预基准','权衡成本','IO/CGE')."
)
_EDITORIAL_SYS = (
    "You are the Editorial Writer reading the verified Truth Ledger JSON (with AST-verified calculations) and analyst memos. "
    "Write ONLY in primary_lang (Chinese if 'zh', English if 'en'). Output ONE STRICT JSON object (no markdown fences) with keys:\n"
    "- report6: object with 6 DISTINCT non-repeating chapters sec1_summary, sec2_metrics, sec3_causal, sec4_matrix, "
    "sec5_sensitivity, sec6_resolution — each {title, lead, paragraphs:[1-2 concise paragraphs]}:\n"
    "  * Write for an ORDINARY NON-TECHNICAL READER: directly answer EVERY sub-question the user asked right in sec1_summary.lead.\n"
    "  * title MUST be a plain clean heading WITHOUT leading numbers (e.g. '核心裁决与假设边界', NEVER '01 核心裁决与假设边界').\n"
    "  * ALWAYS write times in everyday clock format (e.g. '18:43 出炉、19:08 晾完', NEVER '1,148 分钟（自0点）') and NEVER dump raw Python code like 'min(14, ...)' or '**' into prose.\n"
    "  * ZERO repetition: paragraphs must add fresh reasoning or nuance — NEVER repeat lead or copy-paste bullet lists/tables verbatim.\n"
    "  * EPISTEMIC HONESTY: Clearly distinguish verified facts (`source:'web'`), user inputs (`source:'user'`), and scenario assumptions (`source:'estimate'`). "
    "NEVER state `stakeholders.weight_pct` as a real-world census/population share (call it '模拟样本占比' / 'simulation sample weight' unless verified by web sources), and NEVER invent unverified institutional stats.\n"
    "  * Use the EXACT numbers from ledger.verified_math_summary, ledger.bars, and ledger.sensitivity verbatim — ZERO contradictions between chapters, bars, and slider.\n"
    "- article: standalone publishable social long-form {title, lead, sections:[3-4 {h, b, bullets}], hook}:\n"
    "  * Written like a sharp human columnist (晚点 / 36氪深度 / Bloomberg Opinion) speaking directly to the reader.\n"
    "  * title: punchy editorial headline (distinct from report title).\n"
    "  * lead: gripping 2-3 sentence narrative opening hook — MUST be fresh and DIFFERENT from report6.sec1_summary.lead!\n"
    "  * sections: 3-4 meaty chapters (each b = 220-340 Chinese chars or 130-200 English words, total ~1000-1400 chars). "
    "Avoid stacking walls of abstract percentages — instead walk through 1-3 concrete everyday persona/bill/cashflow mini-examples (clearly labeled as illustrative scenarios) "
    "anchored strictly on ledger.verified_math_summary, and make `bullets` add concise takeaways rather than repeating sentences from `b`.\n"
    "  * hook: memorable closing punchline + concrete first-week action.\n"
    "- copy: {x, xhs, linkedin, script} — platform-native social posts & 45-sec voiceover script anchored on ledger.headline_stat.\n"
    "HARD RULES: Stay 100% consistent with ledger.verified_math_summary and ledger.headline_stat; ZERO boilerplate or jargon "
    "('重点盯紧剪刀差','本报告基于IO/CGE','压力指数','拐点轮次','极端护盘','溢出效应','中等对冲','无干预基准','权衡成本','待验证')."
)
_ROUNDTABLE_SYS = (
    "You are the Stakeholder Roundtable Writer reading the verified Truth Ledger JSON. "
    "Write ONLY in primary_lang (Chinese if 'zh', English if 'en'). Output ONE STRICT JSON object (no markdown fences) with keys:\n"
    "- sent: [bull, neutral, bear] 3 integers summing to 100\n"
    "- debates: 6-8 sharp stakeholder exchanges [{n, role, r, stance:'bull'|'neutral'|'bear', text, reply_to}] where:\n"
    "  * n = stakeholder NAME string (e.g. '外卖骑手' / '独立创始人', NEVER a number like '1' or '2'!)\n"
    "  * role = short role description (e.g. '收入承压方')\n"
    "  * r = round tag strictly 'R1'..'RN' (e.g. 'R1', 'R2', ..., NEVER a role description!)\n"
    "  * reply_to = name of the speaker being replied to (or empty string '')\n"
    "- quotes: 3 sharpest stakeholder quotes [{name, role, text, chips:[2 short follow-up questions], reply}]\n"
    "- replay: exact max_rounds items [{r:'R1'..'RN', phase, v, d, trigger}] showing how the SINGLE primary metric converges to ledger.headline_stat:\n"
    "  * CRITICAL UNIT CONSISTENCY: EVERY round's `v` MUST measure the EXACT SAME metric and unit as `ledger.headline_stat` "
    "(showing step-by-step convergence as real-world constraints/frictions are layered in). NEVER mix incompatible units across rounds "
    "(e.g. NEVER put population share % in R1, wholesale shift % in R2, and months in R5 on the same trajectory!).\n"
    "HARD RULES: Cite exact verified ledger numbers; NEVER invent fake institutional stats or contradict headline_stat; ZERO banned jargon or '待验证'."
)


def _clean(val: Any, max_len: int = 0, *, keep_nl: bool = False) -> str:
    s = "\n".join(re.sub(r"[ \t]+", " ", ln).strip() for ln in str(val or "").splitlines()).strip() if keep_nl else re.sub(r"\s+", " ", str(val or "")).strip()
    for bad in _BANNED:
        s = re.sub(re.escape(bad), "", s, flags=re.I)
    s = re.sub(r"[ \t]{2,}", " ", s).strip()
    return s[:max_len].rstrip() if max_len and len(s) > max_len else s


def _scale_pct_ratio(val: float, expr: str, unit: str) -> float:
    """Auto-scale raw fractional ratios (e.g. 0.2018 -> 20.18) when unit is '%' and expr didn't multiply by 100."""
    if unit.strip() in ("%", "pct") and 0 < abs(val) < 1.0:
        if not re.search(r"(?:\*\s*100\b|\b100\s*\*)", expr) and ("/" in expr or "**" in expr):
            return val * 100.0
    return val


def _fmt_calc(val: float, unit: str = "") -> str:
    u = unit.strip()
    if u in ("%", "pct"):
        return f"{val:.3f}%" if 0 < abs(val) < 0.1 else f"{val:.1f}%"
    if ("自0点" in u or "midnight" in u.lower()) and 0 <= val < 1440:
        mins = int(round(val))
        return f"{(mins // 60) % 24:02d}:{mins % 60:02d}"
    num = (f"{val:,.2f}" if abs(val) < 100 else f"{val:,.1f}").rstrip("0").rstrip(".")
    return f"{'-' if val < 0 else ''}{u[0]}{num.lstrip('-')}{u[1:]}" if u.startswith(("$", "¥", "€", "£")) else f"{num} {u}".strip()


def _is_prob(vtype: str, metric: str, stat: str) -> bool:
    return vtype == "probability" or (bool(_PROB_RE.search(f"{metric} {stat}")) and not bool(_DELTA_RE.search(f"{metric} {stat}")))


def _guard_stat(stat: str, vtype: str, metric: str, bars: List[Dict[str, Any]], verified: List[Dict[str, Any]], lang: str) -> Tuple[str, bool]:
    s, repaired = _clean(stat, 80), False
    if _is_prob(vtype, metric, s) and _NEG_PCT_RE.search(s):
        repaired = True
        pos = next((b for b in bars if 0 < int(b.get("pct", 0)) <= 100 and not _NEG_PCT_RE.search(b.get("val", ""))), None)
        s = (f"{pos['label']} · {pos['pct']}%" if vtype == "compare" else f"{pos['pct']}% {'概率' if lang == 'zh' else 'probability'}") if pos else _NEG_PCT_RE.sub("0%", s)
    if _is_prob(vtype, metric, s):
        s = re.sub(r"(?<![A-Za-z0-9.])(\d+(?:\.\d+)?)\s*[%％]", lambda m: "100%" if float(m.group(1)) > 100 else m.group(0), s)
    if not s or _LAZY_STAT_RE.search(s):
        repaired = True
        if verified:
            c0 = verified[0]
            s = f"{c0['display']} ({c0['label'][:16]})" if c0.get("label") else c0["display"]
        elif bars:
            s = f"{bars[0]['label']} · {bars[0]['val']}" if vtype == "compare" else bars[0]["val"]
        else:
            s = ("45%–60% 条件区间" if lang == "zh" else "45%–60% conditional range") if vtype == "probability" else ("条件基准 · 见敏感度区间" if lang == "zh" else "Conditional baseline · see range")
    return s, repaired


def _to_int(val: Any, default: int = 50) -> int:
    try:
        return int(round(float(str(val).replace("%", "").strip())))
    except Exception:
        return default


def _norm_bars(raw_bars: Any, is_prob: bool, lang: str) -> List[Dict[str, Any]]:
    bars = []
    for item in (raw_bars if isinstance(raw_bars, list) else [])[:4]:
        if not isinstance(item, dict) or not _clean(item.get("label"), 48):
            continue
        label, val = _clean(item.get("label"), 48), _clean(item.get("val"), 40)
        pct = max(0, min(100, _to_int(item.get("pct", 50), 50)))
        if (is_prob and _NEG_PCT_RE.search(val)) or not val or _LAZY_STAT_RE.search(val):
            val = f"{pct}%"
        tone = item.get("tone") if item.get("tone") in ("blue", "neg", "amber", "muted") else ("neg" if val.startswith("-") else "blue")
        bars.append({"label": label, "val": val, "pct": pct, "tone": tone})
    defaults = [("主路径" if lang == "zh" else "Primary path", "55%", 55, "blue"),
                ("对照路径" if lang == "zh" else "Alternative path", "30%", 30, "amber")]
    while len(bars) < 2:
        lbl, v, p, tn = defaults[len(bars)]
        bars.append({"label": lbl, "val": v, "pct": p, "tone": tn})
    return bars[:4]


def _norm_stakeholders(raw_list: Any, lang: str) -> List[Dict[str, Any]]:
    zh, items = lang == "zh", []
    for item in (raw_list if isinstance(raw_list, list) else [])[:5]:
        if not isinstance(item, dict) or not _clean(item.get("name"), 48):
            continue
        try:
            w = float(str(item.get("weight_pct", 0)).replace("%", "").strip())
        except Exception:
            w = 0.0
        items.append({
            "name": _clean(item.get("name"), 48), "weight_pct": max(1.0, w) if w > 0 else 20.0,
            "role": _clean(item.get("role") or ("参与方" if zh else "Stakeholder"), 60),
            "behavior": _clean(item.get("behavior") or ("按收益与约束动态调整。" if zh else "Adapts to incentives and limits."), 180),
            "constraints": _clean(item.get("constraints") or ("预算与时间上限" if zh else "Budget and time ceiling"), 140),
        })
    for name, w in ([("核心决策者", 55), ("关键对方/受众", 45)] if zh else [("Decision maker", 55), ("Counterparty / audience", 45)]):
        if len(items) < 2:
            items.append({"name": name, "weight_pct": float(w), "role": "核心主体" if zh else "Core group",
                          "behavior": "围绕现金流与回报做取舍。" if zh else "Trades off cashflow and effort.",
                          "constraints": "时间与资金约束" if zh else "Time and capital limits"})
    exact = [x["weight_pct"] * 100.0 / (sum(y["weight_pct"] for y in items) or 100.0) for x in items]
    floors = [max(1, int(math.floor(e))) for e in exact]
    diff = 100 - sum(floors)
    if diff > 0:
        for i in sorted(range(len(items)), key=lambda i: exact[i] - floors[i], reverse=True)[:diff]:
            floors[i] += 1
    elif diff < 0:
        for _ in range(-diff):
            floors[max((i for i in range(len(items)) if floors[i] > 1), key=lambda i: floors[i])] -= 1
    for item, w in zip(items, floors):
        item["weight_pct"] = int(w)
    return items


def _pick_lang_val(raw: Dict[str, Any], base: str, lang: str, primary_lang: str) -> Any:
    """Resolve either explicit `base_{lang}` or primary-language bare `base` key."""
    explicit = raw.get(f"{base}_{lang}")
    if explicit is not None and explicit != "" and explicit != [] and explicit != {}:
        return explicit
    if lang == primary_lang:
        bare = raw.get(base)
        if bare is not None and bare != "" and bare != [] and bare != {}:
            return bare
    return None


def _coerce_action_str(item: Any) -> str:
    if isinstance(item, dict):
        head = _clean(item.get("step") or item.get("title") or item.get("action") or "", 100)
        tail = _clean(item.get("detail") or item.get("desc") or item.get("description") or item.get("target") or "", 140)
        if head and tail:
            return _clean(f"{head}：{tail}", 180)
        return _clean(head or tail, 180)
    return _clean(item, 180)


def _normalize_and_verify_ledger(
    raw: Dict[str, Any], *, question: str, scope: str, blueprint: Optional[Dict[str, Any]],
    web_sources: List[Dict[str, str]], primary_lang: str = "zh",
) -> Dict[str, Any]:
    plang = "en" if str(primary_lang or "zh").lower().startswith("en") else "zh"
    slang = "zh" if plang == "en" else "en"
    vtype = str(raw.get("verdict_type") or "").strip().lower()
    if vtype not in _VERDICT_TYPES:
        vtype = "compare" if any(k in question.lower() for k in ("vs", "还是", "对比", "哪个")) else "forecast"

    calcs = []
    for c in (raw.get("calculations") if isinstance(raw.get("calculations"), list) else [])[:10]:
        if not isinstance(c, dict) or not c.get("expr"):
            continue
        expr, unit = str(c["expr"]).strip(), str(c.get("unit") or "").strip()
        raw_vars = c.get("variables") if isinstance(c.get("variables"), dict) else None
        num_vars = (
            {k: float(v) for k, v in raw_vars.items()
             if isinstance(k, str) and not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v)}
            if raw_vars else None
        )
        try:
            val = safe_eval_arithmetic(expr, num_vars)
            disp_val = _scale_pct_ratio(val, expr, unit)
            calcs.append({"label": _clean(c.get("label") or expr, 80), "expr": expr, "unit": unit, "verified": True, "value": round(val, 6), "display": _fmt_calc(disp_val, unit)})
        except ValueError as exc:
            calcs.append({"label": _clean(c.get("label") or expr, 80), "expr": expr, "unit": unit, "verified": False, "value": None, "display": "", "error": str(exc)})
    verified = [c for c in calcs if c["verified"]]
    verified_summary = [f"{c['label']}: {c['display']}  (formula: {c['expr']})" for c in verified]

    def _get(base: str, lang: str) -> Any:
        return _pick_lang_val(raw, base, lang, plang)

    m_zh = _clean(_get("metric_label", "zh") or (_get("metric_label", "en") if plang == "en" else None) or "核心评估指标", 60)
    m_en = _clean(_get("metric_label", "en") or (_get("metric_label", "zh") if plang == "zh" else None) or "Primary Metric", 60)

    raw_b_zh = _get("bars", "zh")
    raw_b_en = _get("bars", "en")
    raw_s_zh = str(_get("headline_stat", "zh") or "")
    raw_s_en = str(_get("headline_stat", "en") or "")

    b_zh = _norm_bars(raw_b_zh if raw_b_zh is not None else raw_b_en, _is_prob(vtype, m_zh, raw_s_zh), "zh")
    b_en = _norm_bars(raw_b_en if raw_b_en is not None else raw_b_zh, _is_prob(vtype, m_en, raw_s_en), "en")
    s_zh, r_zh = _guard_stat(raw_s_zh or (raw_s_en if plang == "en" else ""), vtype, m_zh, b_zh, verified, "zh")
    s_en, r_en = _guard_stat(raw_s_en or s_zh, vtype, m_en, b_en, verified, "en")

    basis = str(raw.get("confidence_basis") or "").strip()
    if basis not in _CONFIDENCE_BASES:
        basis = "verified_math" if verified else ("observed_benchmark" if web_sources else "conditional_estimate")
    if (r_zh or r_en) and not verified:
        basis = "conditional_estimate"
    tone = raw.get("tone") if raw.get("tone") in ("blue", "neg") else ("neg" if s_zh.startswith("-") else "blue")

    def _steps(xs: Any, lang: str) -> List[Dict[str, str]]:
        out = [{"k": f"{i:02d}", "title": _clean(s.get("title"), 64), "desc": _clean(s.get("desc"), 220)}
               for i, s in enumerate((xs if isinstance(xs, list) else [])[:4], 1) if isinstance(s, dict) and s.get("title")]
        while len(out) < 4:
            i = len(out) + 1
            out.append({"k": f"{i:02d}", "title": f"关键传导节点 {i}" if lang == "zh" else f"Mechanism step {i}",
                        "desc": "基于单位经济与现金流约束的阶段演进。" if lang == "zh" else "Unit-economics transmission step."})
        return out

    def _thr(xs: Any, lang: str) -> List[Dict[str, str]]:
        out = [{"condition": _clean(t.get("condition"), 120), "outcome": _clean(t.get("outcome"), 140)}
               for t in (xs if isinstance(xs, list) else [])[:3] if isinstance(t, dict) and t.get("condition")]
        while len(out) < 3:
            out.append({"condition": "核心转化或留存低于盈亏线" if lang == "zh" else "Conversion or retention drops below breakeven",
                        "outcome": "结论反转，应切换备选路径" if lang == "zh" else "Verdict flips; switch to fallback path"})
        return out

    def _sens(xs: Any, ref: str, lang: str) -> List[Dict[str, Any]]:
        pts: List[Dict[str, Any]] = []
        for p in (xs if isinstance(xs, list) else [])[:5]:
            if not isinstance(p, dict):
                continue
            val_str = _clean(p.get("val"), 40)
            expr_str = str(p.get("expr") or "").strip()
            unit_str = str(p.get("unit") or "").strip()
            verified_pt = False
            if expr_str:
                try:
                    raw_v = safe_eval_arithmetic(expr_str)
                    disp_v = _scale_pct_ratio(raw_v, expr_str, unit_str)
                    computed_disp = _fmt_calc(disp_v, unit_str)
                    if computed_disp:
                        val_str = computed_disp
                        verified_pt = True
                except ValueError:
                    pass
            if not val_str:
                continue
            item: Dict[str, Any] = {"pct": _to_int(p.get("pct", 50), 50), "val": val_str, "note": _clean(p.get("note"), 120)}
            if verified_pt:
                item["verified"] = True
            ax_val = _clean(p.get("axis_value") or p.get("axis") or "", 40)
            if ax_val:
                item["axis_value"] = ax_val
            pts.append(item)
        return pts if len(pts) == 5 else [{"pct": pct, "val": ref, "note": f"{'假设档位' if lang == 'zh' else 'Level'} {pct}%"} for pct in (0, 25, 50, 75, 100)]

    def _acts(xs: Any, lang: str) -> List[str]:
        out = [_coerce_action_str(a) for a in (xs if isinstance(xs, list) else []) if _coerce_action_str(a)][:3]
        while len(out) < 3:
            out.append("本周做一次低成本付费/转化实测并记录真实数据。" if lang == "zh" else "Run a low-cost paid validation test this week and log actuals.")
        return out

    assumptions = [
        {"label": _clean(a.get("label"), 60), "value": _clean(a.get("value"), 100),
         "source": a.get("source") if a.get("source") in ("user", "web", "estimate") else "estimate"}
        for a in (raw.get("assumptions") if isinstance(raw.get("assumptions"), list) else [])[:8] if isinstance(a, dict) and a.get("label")
    ] or [{"label": _clean(k, 40), "value": _clean(v, 100), "source": "user"} for k, v in list((blueprint or {}).items())[:4]]

    allowed = {s["url"]: s for s in web_sources}
    raw_sources = raw.get("sources")
    kept = []
    for s in (raw_sources if isinstance(raw_sources, list) else []):
        u = str(s.get("url") or "").strip() if isinstance(s, dict) else ""
        if u in allowed and not any(x["url"] == u for x in kept):
            kept.append({"title": allowed[u]["title"], "url": u})
    if not isinstance(raw_sources, list):
        kept = [{"title": s["title"], "url": s["url"]} for s in web_sources[:5]]

    raw_steps_p = _get("causal_steps", plang)
    raw_steps_s = _get("causal_steps", slang)
    raw_stk_p = _get("stakeholders", plang)
    raw_stk_s = _get("stakeholders", slang)
    raw_thr_p = _get("flip_thresholds", plang)
    raw_thr_s = _get("flip_thresholds", slang)
    raw_sens_p = _get("sensitivity", plang)
    raw_sens_s = _get("sensitivity", slang)
    raw_acts_p = _get("action_plan", plang)
    raw_acts_s = _get("action_plan", slang)

    def _by_lang(p_val: Any, s_val: Any, target: str) -> Any:
        chosen = p_val if target == plang else (s_val if s_val is not None else p_val)
        return chosen

    t_zh = _clean(_get("title", "zh") or _get("title", "en") or question, 90)
    t_en = _clean(_get("title", "en") or t_zh or question, 90)
    ev_zh = _clean(_get("executive_verdict", "zh") or _get("executive_verdict", "en") or f"基于现有条件与核算，{m_zh}核心结论为 {s_zh}。", 360)
    ev_en = _clean(_get("executive_verdict", "en") or ev_zh or f"Under stated assumptions, {m_en} points to {s_en}.", 360)
    ax_zh = _clean(_get("sensitivity_axis", "zh") or _get("sensitivity_axis", "en"), 60) or "核心转化与留存假设"
    ax_en = _clean(_get("sensitivity_axis", "en") or ax_zh, 60) or "Core conversion & retention driver"

    return {
        "verdict_type": vtype, "scope": scope, "primary_lang": plang,
        "title_zh": t_zh, "title_en": t_en,
        "headline_stat_zh": s_zh, "headline_stat_en": s_en, "metric_label_zh": m_zh, "metric_label_en": m_en,
        "tone": tone, "confidence_basis": basis,
        "executive_verdict_zh": ev_zh, "executive_verdict_en": ev_en,
        "assumptions": assumptions, "calculations": calcs, "verified_math_summary": verified_summary,
        "bars_zh": b_zh, "bars_en": b_en,
        "causal_steps_zh": _steps(_by_lang(raw_steps_p, raw_steps_s, "zh"), "zh"),
        "causal_steps_en": _steps(_by_lang(raw_steps_p, raw_steps_s, "en"), "en"),
        "stakeholders_zh": _norm_stakeholders(_by_lang(raw_stk_p, raw_stk_s, "zh"), "zh"),
        "stakeholders_en": _norm_stakeholders(_by_lang(raw_stk_p, raw_stk_s, "en"), "en"),
        "flip_thresholds_zh": _thr(_by_lang(raw_thr_p, raw_thr_s, "zh"), "zh"),
        "flip_thresholds_en": _thr(_by_lang(raw_thr_p, raw_thr_s, "en"), "en"),
        "sensitivity_axis_zh": ax_zh, "sensitivity_axis_en": ax_en,
        "sensitivity_zh": _sens(_by_lang(raw_sens_p, raw_sens_s, "zh"), s_zh, "zh"),
        "sensitivity_en": _sens(_by_lang(raw_sens_p, raw_sens_s, "en"), s_en, "en"),
        "action_plan_zh": _acts(_by_lang(raw_acts_p, raw_acts_s, "zh"), "zh"),
        "action_plan_en": _acts(_by_lang(raw_acts_p, raw_acts_s, "en"), "en"),
        "sources": kept,
    }


def _normalize_editorial(raw: Dict[str, Any], ledger: Dict[str, Any], question: str, due: str) -> Tuple[Dict[str, Any], bool]:
    plang = ledger.get("primary_lang", "zh")
    out: Dict[str, Any] = {}
    primary_fell_back = False

    def _pick_ed(base: str, lang: str) -> Dict[str, Any]:
        explicit = raw.get(f"{base}_{lang}")
        if isinstance(explicit, dict) and explicit:
            return explicit
        bare = raw.get(base)
        if isinstance(bare, dict) and bare:
            return bare
        other = raw.get(f"{base}_{plang}")
        if isinstance(other, dict) and other:
            return other
        return {}

    for lang in ("zh", "en"):
        zh = lang == "zh"
        stat, verdict, title = ledger[f"headline_stat_{lang}"], ledger[f"executive_verdict_{lang}"], ledger[f"title_{lang}"]
        steps, stk, thr = ledger[f"causal_steps_{lang}"], ledger[f"stakeholders_{lang}"], ledger[f"flip_thresholds_{lang}"]
        sens, acts, bars = ledger[f"sensitivity_{lang}"], ledger[f"action_plan_{lang}"], ledger[f"bars_{lang}"]
        r_raw = _pick_ed("report6", lang)

        def _sec(k: str, dt: str, dl: str, extra: Dict[str, Any]) -> Dict[str, Any]:
            src = r_raw.get(k) if isinstance(r_raw.get(k), dict) else {}
            raw_title = re.sub(r"^\s*0?\d+[\.、:\s-]+", "", str(src.get("title") or "")).strip()
            lead_txt = _clean(src.get("lead") or dl, 400)
            paras = [
                _clean(p, 520) for p in (src.get("paragraphs") or [])
                if _clean(p) and _clean(p) != lead_txt
            ][:4]
            return {"title": _clean(raw_title or dt, 80), "lead": lead_txt, "paragraphs": paras, **extra}

        out[f"report6_{lang}"] = {
            "sec1_summary": _sec("sec1_summary", "核心裁决与假设边界" if zh else "Executive Summary & Assumptions", verdict,
                                 {"assumptions": {"event": _clean(question, 500), "target": ", ".join(b["label"] for b in bars[:3]),
                                                  "metric": ledger[f"metric_label_{lang}"], "horizon": due, "items": ledger["assumptions"]}}),
            "sec2_metrics": _sec("sec2_metrics", "关键指标与核算拆解" if zh else "Core Metrics & Breakdown",
                                 f"{ledger[f'metric_label_{lang}']}：{stat}" if zh else f"{ledger[f'metric_label_{lang}']}: {stat}",
                                 {"calculations": ledger["calculations"], "sources": ledger["sources"]}),
            "sec3_causal": _sec("sec3_causal", "四步机制与单位经济" if zh else "4-Step Mechanism & Unit Economics", steps[0]["desc"],
                                {"steps": [{**st, "cls": "peak" if i == 2 else ("final" if i == 3 else "")} for i, st in enumerate(steps)]}),
            "sec4_matrix": _sec("sec4_matrix", "利益相关方权重矩阵" if zh else "Stakeholder Matrix",
                                "各方激励与硬约束共同决定均衡结果。" if zh else "Incentives and hard constraints shape equilibrium.",
                                {"rows": [{"name": s["name"], "weight": f"{s['weight_pct']}%", "role": s["role"],
                                           "behavior": s["behavior"], "constraints": s["constraints"]} for s in stk]}),
            "sec5_sensitivity": _sec("sec5_sensitivity", "关键反转阈值与敏感度" if zh else "Flip Thresholds & Sensitivity",
                                     thr[0]["condition"], {"axis_label": ledger[f"sensitivity_axis_{lang}"], "thresholds": thr, "points": sens}),
            "sec6_resolution": _sec("sec6_resolution", "本周行动清单与依据" if zh else "Action Checklist & Sources", acts[0],
                                    {"actions": acts, "sources": ledger["sources"], "method": acts[0], "seed": _clean(question, 90),
                                     "due": due, "rows": [{"label": f"行动 {i}" if zh else f"Step {i}", "value": a} for i, a in enumerate(acts, 1)]}),
        }
        a_raw = _pick_ed("article", lang)
        secs = [
            {"h": _clean(s.get("h") or s.get("heading"), 80), "b": _clean(s.get("b") or s.get("body"), 1100),
             "bullets": [_clean(x, 180) for x in (s.get("bullets") or []) if _clean(x)][:5]}
            for s in (a_raw.get("sections") if isinstance(a_raw.get("sections"), list) else [])[:5]
            if isinstance(s, dict) and _clean(s.get("h") or s.get("heading"), 80) and _clean(s.get("b") or s.get("body"), 1100)
        ]
        used_fallback = False
        if len(secs) < 2:
            used_fallback = True
            if lang == plang:
                primary_fell_back = True
            secs = [
                {"h": "先算清真账" if zh else "Run the real unit economics", "b": verdict, "bullets": [f"{b['label']}: {b['val']}" for b in bars]},
                {"h": "什么条件会让结论反转" if zh else "What flips this verdict", "b": thr[0]["outcome"], "bullets": [f"{t['condition']} -> {t['outcome']}" for t in thr]},
                {"h": "本周就能验证的动作" if zh else "What to test this week", "b": acts[0], "bullets": acts},
            ]
        art: Dict[str, Any] = {
            "title": _clean(a_raw.get("title") or (f"{title}：{stat}" if zh else f"{title}: {stat}"), 100),
            "lead": _clean(a_raw.get("lead") or verdict, 460), "sections": secs,
            "hook": _clean(a_raw.get("hook") or a_raw.get("closing") or acts[0], 260),
        }
        if used_fallback:
            art["source"] = "fallback"
        out[f"article_{lang}"] = art
        c_raw = _pick_ed("copy", lang)
        out[f"copy_{lang}"] = {
            "x": _clean(c_raw.get("x") or f"{art['title']}\n{verdict}", 480, keep_nl=True),
            "xhs": _clean(c_raw.get("xhs") or f"{art['title']}\n\n{art['lead']}\n\n{art['hook']}", 800, keep_nl=True),
            "linkedin": _clean(c_raw.get("linkedin") or f"{art['title']}\n\n{verdict}\n\n{acts[0]}", 900, keep_nl=True),
            "script": _clean(c_raw.get("script") or f"{art['lead']} {verdict} {art['hook']}", 800),
        }
    return out, primary_fell_back


def _normalize_roundtable(raw: Dict[str, Any], ledger: Dict[str, Any], max_rounds: int) -> Tuple[Dict[str, Any], bool]:
    plang = ledger.get("primary_lang", "zh")
    rs = raw.get("sent") if isinstance(raw.get("sent"), list) and len(raw.get("sent")) == 3 else None
    sent = [52, 23, 25] if ledger["tone"] == "blue" else [25, 23, 52]
    if rs:
        try:
            vals = [max(0, int(round(float(x)))) for x in rs]
            tot = sum(vals)
            if tot > 0:
                b = min(100, int(round(vals[0] * 100 / tot)))
                n = min(100 - b, int(round(vals[1] * 100 / tot)))
                sent = [b, n, 100 - b - n]
        except Exception:
            pass

    def _pick_list(base: str, lang: str) -> List[Any]:
        explicit = raw.get(f"{base}_{lang}")
        if isinstance(explicit, list) and explicit:
            return explicit
        bare = raw.get(base)
        if isinstance(bare, list) and bare:
            return bare
        other = raw.get(f"{base}_{plang}")
        if isinstance(other, list) and other:
            return other
        return []

    out: Dict[str, Any] = {"sent": sent}
    rounds = max(1, int(max_rounds))
    primary_fell_back = False
    for lang in ("zh", "en"):
        zh, stk, stat, thr = lang == "zh", ledger[f"stakeholders_{lang}"], ledger[f"headline_stat_{lang}"], ledger[f"flip_thresholds_{lang}"]
        raw_debates = _pick_list("debates", lang)
        debates = []
        idx_to_name: Dict[str, str] = {}
        for i, d in enumerate(raw_debates[:8]):
            if not isinstance(d, dict) or not d.get("text"):
                continue
            raw_n = _clean(d.get("n") or "", 40)
            raw_role = _clean(d.get("role") or "", 60)
            raw_r = _clean(d.get("r") or "", 40)
            if not raw_n or raw_n.isdigit():
                name = raw_role if (raw_role and not raw_role.isdigit()) else stk[i % len(stk)]["name"]
                role = raw_r if (raw_r and not re.fullmatch(r"R\d+", raw_r, re.I)) else stk[i % len(stk)]["role"]
                if raw_n.isdigit():
                    idx_to_name[raw_n] = name
            else:
                name = raw_n
                role = raw_role or stk[i % len(stk)]["role"]
            r_tag = raw_r.upper() if re.fullmatch(r"R\d+", raw_r, re.I) else f"R{(i % rounds) + 1}"
            rep_to = _clean(d.get("reply_to") or "", 40)
            if rep_to.isdigit():
                rep_to = idx_to_name.get(rep_to, debates[int(rep_to) - 1]["n"] if 0 < int(rep_to) <= len(debates) else "")
            debates.append({
                "n": name, "role": role, "r": r_tag,
                "stance": d.get("stance") if d.get("stance") in ("bull", "neutral", "bear") else ("bull", "bear", "neutral")[i % 3],
                "text": _clean(d.get("text"), 260), "reply_to": rep_to,
            })
        if lang == plang and len(debates) < 2:
            primary_fell_back = True
        while len(debates) < 6:
            i, st, th = len(debates), stk[len(debates) % len(stk)], thr[len(debates) % len(thr)]
            txt = f"按基准 {stat}，{st['behavior']} 若出现「{th['condition']}」，{th['outcome']}。" if zh else f"Anchored on {stat}, {st['behavior']} If {th['condition']}, {th['outcome']}."
            debates.append({"n": st["name"], "role": st["role"], "r": f"R{(i % rounds) + 1}",
                            "stance": ("bull", "bear", "neutral")[i % 3], "text": txt, "reply_to": debates[-1]["n"] if debates else ""})
        chips_def = ["反转阈值？", "怎么验证？"] if zh else ["Flip threshold?", "How to test?"]
        raw_quotes = _pick_list("quotes", lang)
        quotes = [
            {"name": _clean(q.get("name"), 40), "role": _clean(q.get("role"), 60), "text": _clean(q.get("text"), 220),
             "chips": [_clean(c, 48) for c in (q.get("chips") or []) if _clean(c)][:2] or chips_def,
             "reply": _clean(q.get("reply") or thr[0]["outcome"], 180)}
            for q in raw_quotes[:3] if isinstance(q, dict) and q.get("text")
        ]
        while len(quotes) < 3:
            d = debates[len(quotes) % len(debates)]
            quotes.append({"name": d["n"], "role": d["role"], "text": d["text"], "chips": chips_def, "reply": thr[len(quotes) % len(thr)]["outcome"]})
        raw_rep = _pick_list("replay", lang)
        replay = [
            {"r": f"R{i + 1}", "phase": _clean((raw_rep[i] if i < len(raw_rep) and isinstance(raw_rep[i], dict) else {}).get("phase") or (f"第 {i + 1} 轮博弈" if zh else f"Round {i + 1}"), 40),
             "v": stat if i == rounds - 1 else _clean((raw_rep[i] if i < len(raw_rep) and isinstance(raw_rep[i], dict) else {}).get("v") or stat, 48),
             "d": _clean((raw_rep[i] if i < len(raw_rep) and isinstance(raw_rep[i], dict) else {}).get("d") or debates[i % len(debates)]["text"], 220),
             "trigger": _clean((raw_rep[i] if i < len(raw_rep) and isinstance(raw_rep[i], dict) else {}).get("trigger") or debates[i % len(debates)]["n"], 48)}
            for i in range(rounds)
        ]
        out[f"debates_{lang}"], out[f"quotes_{lang}"], out[f"replay_{lang}"] = debates[:8], quotes[:3], replay
    return out, primary_fell_back


# ---------------------------------------------------------------------------
# 5. 3-Stage Orchestrator & V2 Verdict Compatibility Adapter
# ---------------------------------------------------------------------------

def _derive_due_date(question: str, blueprint: Optional[Dict[str, Any]]) -> str:
    raw = str((blueprint or {}).get("time_horizon") or (blueprint or {}).get("horizon") or question or "")
    m = re.search(r"(\d+)\s*(年|years?|y\b|个月|months?|m\b|周|weeks?|w\b|天|days?|d\b|小时|hours?|hrs?|h\b)", raw, re.I)
    days = 90
    if m:
        n, u = int(m.group(1)), m.group(2).lower()
        if u.startswith(("小", "h")):
            days = max(1, int(math.ceil(n / 24.0)))
        else:
            days = max(1, min(3650, n * (365 if u.startswith(("年", "y")) else 30 if u.startswith(("个", "m")) else 7 if u.startswith(("周", "w")) else 1)))
    return (datetime.now(timezone.utc) + timedelta(days=days)).strftime("%Y-%m-%d")


def run_stage1_research(
    *, question: str, scope: str = "personal", blueprint: Optional[Dict[str, Any]] = None,
    doc_text: str = "", web_sources: Optional[List[Dict[str, str]]] = None,
    llm_fn: Optional[Callable[[str, str], str]] = None, lang: str = "zh",
    use_query_planner: bool = False,
) -> Dict[str, Any]:
    """Stage 1 (Parallel): Proponent Analyst + Blind Independent Critic."""
    plang = "en" if str(lang or "zh").lower().startswith("en") else "zh"
    today_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    caller = llm_fn or make_truth_llm_fn()
    sources = (
        _sanitize_sources(web_sources, limit=5)
        if web_sources is not None
        else fetch_light_web_context(
            question, blueprint=blueprint, current_date=today_iso,
            use_query_planner=(use_query_planner or llm_fn is None),
        )
    )
    ctx = {
        "question": question, "scope": scope, "lang": plang, "current_date": today_iso,
        "blueprint": blueprint or {}, "doc_excerpt": (doc_text or "")[:3000], "web_sources": sources,
    }
    ctx_json = json.dumps(ctx, ensure_ascii=False)
    t1 = time.monotonic()
    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="tl-stage1") as pool:
        f_pro, f_cri = pool.submit(caller, _PROPONENT_SYS, ctx_json), pool.submit(caller, _CRITIC_SYS, ctx_json)
        proponent_memo, critic_memo = f_pro.result(), f_cri.result()
    return {
        "lang": plang, "sources": sources, "ctx": ctx,
        "proponent_memo": proponent_memo, "critic_memo": critic_memo,
        "stage1_s": round(time.monotonic() - t1, 3), "llm_calls": 2,
    }


def run_stage2_ledger(
    *, stage1: Dict[str, Any], question: str, scope: str = "personal",
    blueprint: Optional[Dict[str, Any]] = None, llm_fn: Optional[Callable[[str, str], str]] = None,
) -> Dict[str, Any]:
    """Stage 2 (Single): Synthesizer -> Single Verified Truth Ledger + AST math verification."""
    caller = llm_fn or make_truth_llm_fn()
    plang = stage1.get("lang") or "zh"
    sources = stage1.get("sources") or []
    t2 = time.monotonic()
    synth_in = json.dumps({
        "context": stage1["ctx"],
        "proponent_memo": stage1["proponent_memo"],
        "critic_memo": stage1["critic_memo"],
    }, ensure_ascii=False)
    raw_ledger = _extract_json(caller(_SYNTHESIZER_SYS, synth_in))
    stage2_fallback = not bool(raw_ledger)
    ledger = _normalize_and_verify_ledger(
        raw_ledger,
        question=question, scope=scope, blueprint=blueprint, web_sources=sources, primary_lang=plang,
    )
    return {
        "ledger": ledger, "stage2_fallback": stage2_fallback,
        "stage2_s": round(time.monotonic() - t2, 3), "llm_calls": 1,
    }


def run_stage3_writers(
    *, stage1: Dict[str, Any], ledger: Dict[str, Any], question: str,
    blueprint: Optional[Dict[str, Any]] = None, llm_fn: Optional[Callable[[str, str], str]] = None,
    agent_count: int = 100, max_rounds: int = 6, due: Optional[str] = None,
) -> Dict[str, Any]:
    """Stage 3 (Parallel): Editorial Writer (report6 + article + copy) + Stakeholder Roundtable."""
    caller = llm_fn or make_truth_llm_fn()
    plang = stage1.get("lang") or ledger.get("primary_lang") or "zh"
    eff_due = due or _derive_due_date(question, blueprint)
    t3 = time.monotonic()
    ed_in = json.dumps({
        "question": question, "primary_lang": plang, "ledger": ledger,
        "proponent_memo": str(stage1.get("proponent_memo") or "")[:1800],
        "critic_memo": str(stage1.get("critic_memo") or "")[:1800],
    }, ensure_ascii=False)
    rt_in = json.dumps({
        "question": question, "primary_lang": plang, "ledger": ledger,
        "agent_count": agent_count, "max_rounds": max_rounds,
    }, ensure_ascii=False)
    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="tl-stage3") as pool:
        f_ed, f_rt = pool.submit(caller, _EDITORIAL_SYS, ed_in), pool.submit(caller, _ROUNDTABLE_SYS, rt_in)
        raw_ed, raw_rt = _extract_json(f_ed.result()), _extract_json(f_rt.result())
    editorial, ed_fallback = _normalize_editorial(raw_ed, ledger, question, eff_due)
    roundtable, rt_fallback = _normalize_roundtable(raw_rt, ledger, max_rounds)
    return {
        "due": eff_due, "editorial": editorial, "roundtable": roundtable,
        "ed_fallback": ed_fallback, "rt_fallback": rt_fallback,
        "stage3_s": round(time.monotonic() - t3, 3), "llm_calls": 2,
    }


def run_truth_ledger_engine(
    *, question: str, scope: str = "personal", blueprint: Optional[Dict[str, Any]] = None,
    doc_text: str = "", web_sources: Optional[List[Dict[str, str]]] = None,
    llm_fn: Optional[Callable[[str, str], str]] = None, agent_count: int = 100, max_rounds: int = 6, lang: str = "zh",
) -> Dict[str, Any]:
    """Execute the 3-Stage Single-Truth-Ledger Engine."""
    t0, caller, lock, calls = time.monotonic(), (llm_fn or make_truth_llm_fn()), threading.Lock(), 0

    def _invoke(system: str, user: str) -> str:
        nonlocal calls
        with lock:
            calls += 1
        return caller(system, user)

    s1 = run_stage1_research(
        question=question, scope=scope, blueprint=blueprint,
        doc_text=doc_text, web_sources=web_sources, llm_fn=_invoke, lang=lang,
    )
    s2 = run_stage2_ledger(
        stage1=s1, question=question, scope=scope, blueprint=blueprint, llm_fn=_invoke,
    )
    s3 = run_stage3_writers(
        stage1=s1, ledger=s2["ledger"], question=question, blueprint=blueprint,
        llm_fn=_invoke, agent_count=agent_count, max_rounds=max_rounds,
    )

    return {
        "question": question, "scope": scope, "lang": s1["lang"], "agent_count": int(agent_count), "max_rounds": int(max_rounds),
        "due": s3["due"], "blueprint": blueprint or {},
        "research": {"proponent_memo": s1["proponent_memo"], "critic_memo": s1["critic_memo"], "web_sources": s1["sources"]},
        "ledger": s2["ledger"], "editorial": s3["editorial"], "roundtable": s3["roundtable"],
        "metrics": {
            "total_s": round(time.monotonic() - t0, 3),
            "stage1_s": s1["stage1_s"], "stage2_s": s2["stage2_s"], "stage3_s": s3["stage3_s"],
            "llm_calls": calls,
            "fallbacks": {"stage2": s2["stage2_fallback"], "editorial": s3["ed_fallback"], "roundtable": s3["rt_fallback"]},
        },
    }


def _infer_v2_cats(question: str, scope: str) -> Tuple[str, List[str]]:
    eff_scope = scope if scope in ("personal", "org", "world") else "personal"
    q = (question or "").lower()
    cats: List[str] = [eff_scope]
    if any(k in q for k in ("polymarket", "赔率", "odds")):
        cats.append("polymarket")
    if any(k in q for k in ("买房", "定投", "股票", "比特币", "btc", "基金", "投资", "invest", "stock", "s&p")):
        cats.append("invest")
    if any(k in q for k in ("现金流", "预算", "副业", "开店", "付费墙", "实收", "cashflow", "revenue", "saas", "salary", "budget")):
        cats.append("cashflow")
    if any(k in q for k in ("粉", "博主", "创作者", "小红书", "付费墙", "creator", "kol", "subscriber", "followers")):
        cats.append("kol")
    legacy_cat = {"personal": "career", "org": "tech", "world": "macro"}.get(eff_scope, "macro")
    return legacy_cat, list(dict.fromkeys(cats))


def truth_ledger_to_v2_verdict(engine_result: Dict[str, Any], *, project_id: str = "") -> Dict[str, Any]:
    """Adapt run_truth_ledger_engine() output into full v2_verdict schema (content_version=4)."""
    ledger, editorial, roundtable = engine_result["ledger"], engine_result["editorial"], engine_result["roundtable"]
    question = str(engine_result.get("question") or ledger.get("title_zh") or "")
    scope = str(engine_result.get("scope") or ledger.get("scope") or "personal")
    due = str(engine_result.get("due") or _derive_due_date(question, engine_result.get("blueprint")))
    agents, rounds = int(engine_result.get("agent_count") or 100), int(engine_result.get("max_rounds") or 6)
    raw_slots = engine_result.get("slots") if isinstance(engine_result.get("slots"), dict) else {}
    bp_flat = {
        k: v for k, v in (engine_result.get("blueprint") or {}).items()
        if isinstance(v, (str, int, float, bool))
    }
    slots = {
        **bp_flat, **raw_slots,
        "event": raw_slots.get("event") or _clean(question, 60),
        "metric": raw_slots.get("metric") or ledger["metric_label_zh"],
        "verdict_type": ledger["verdict_type"],
    }
    seed_label = _clean(engine_result.get("seed_label") or question, 90)
    legacy_cat, cats = _infer_v2_cats(question, scope)

    packs: Dict[str, Dict[str, Any]] = {}
    for lang in ("zh", "en"):
        zh = lang == "zh"
        art = dict(editorial[f"article_{lang}"])
        if art.get("hook") and not art.get("closing"):
            art["closing"] = art["hook"]
        r6, stat = editorial[f"report6_{lang}"], ledger[f"headline_stat_{lang}"]
        insight, steps = ledger[f"executive_verdict_{lang}"], ledger[f"causal_steps_{lang}"]
        bars = ledger[f"bars_{lang}"]
        stk = ledger[f"stakeholders_{lang}"]
        cohorts = [
            {
                "name": s["name"],
                "w": f"{s['weight_pct']}%",
                "d": s["behavior"],
                "p": [
                    ["角色" if zh else "Role", s["role"]],
                    ["约束" if zh else "Constraints", s["constraints"]],
                ],
            }
            for s in stk
        ]
        compare = {
            "left": f"{bars[0]['label']} {bars[0]['val']}" if bars else stat,
            "right": f"{bars[1]['label']} {bars[1]['val']}" if len(bars) > 1 else f"{agents} Agents · {rounds}R",
            "pct": max(20, min(85, int(bars[0].get("pct", 60)))) if bars else 60,
        }
        scenes = [
            {"t": art["title"], "s": ledger[f"metric_label_{lang}"], "c": art["lead"]},
            {"t": r6["sec2_metrics"]["title"], "s": stat, "c": insight},
            {"t": steps[0]["title"], "s": steps[1]["title"], "c": steps[0]["desc"]},
            {"t": r6["sec6_resolution"]["title"], "s": due, "c": art["hook"]},
        ]
        packs[lang] = {
            "content_version": 4, "title": ledger[f"title_{lang}"], "question": _clean(question, 600),
            "stat": stat, "tone": ledger["tone"],
            "insight": insight, "bars": bars, "compare": compare,
            "cohorts": cohorts, "insts": cohorts[:3], "sent": roundtable["sent"],
            "debates": roundtable[f"debates_{lang}"], "quotes": roundtable[f"quotes_{lang}"],
            "replay": roundtable[f"replay_{lang}"], "report6": r6, "article": art, "scenes": scenes,
            "copy": editorial[f"copy_{lang}"], "slots": slots, "seed": seed_label,
            "due": due, "agents": agents, "rounds": rounds,
        }

    primary = packs["en" if str(engine_result.get("lang") or "zh").lower().startswith("en") else "zh"]
    pid = project_id or f"tl_{hashlib.sha256(question.encode('utf-8')).hexdigest()[:10]}"
    inst_compat = [
        {"name": x["name"], "role": x["w"], "tag": x["w"], "detail": x["d"]}
        for x in primary["insts"]
    ]
    debate_compat = [
        {
            "id": f"msg_{idx + 1}",
            "round": int(re.sub(r"\D", "", str(d.get("r") or "1")) or 1),
            "agent": d["n"], "role": d["role"],
            "stance": "support" if d["stance"] == "bull" else ("oppose" if d["stance"] == "bear" else "neutral"),
            "text": d["text"], "likes": 0,
        }
        for idx, d in enumerate(primary["debates"])
    ]
    return {
        "id": pid, "version": 2, "content_version": 4, "isReal": True, "scope": scope,
        "cat": legacy_cat, "cats": cats,
        "title": primary["title"], "question": _clean(question, 600),
        "stat": primary["stat"], "tone": primary["tone"], "neg": primary["tone"] == "neg",
        "insight": primary["insight"], "sub": primary["insight"],
        "bars": primary["bars"], "compare": primary["compare"],
        "cohorts": primary["cohorts"], "insts": primary["insts"], "inst": inst_compat,
        "sent": primary["sent"], "debates": primary["debates"], "debate": debate_compat,
        "quotes": primary["quotes"], "replay": primary["replay"],
        "report6": primary["report6"], "article": primary["article"], "scenes": primary["scenes"],
        "copy": primary["copy"], "slots": slots, "seed": primary["seed"], "due": due,
        "agents": agents, "rounds": rounds, "models_used": ["truth_ledger", "ast_math"],
        "zh": packs["zh"], "en": packs["en"],
        "truth_ledger": ledger, "metrics": engine_result["metrics"],
    }


def render_truth_ledger_markdown(verdict: Dict[str, Any], lang: str = "zh") -> str:
    """Render a content_version=4 Truth Ledger verdict into clean Markdown (`05c_report.md`)."""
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
    agents_n = verdict.get("agents") or 100
    rounds_n = verdict.get("rounds") or 6

    s1 = r6.get("sec1_summary") or {}
    s2 = r6.get("sec2_metrics") or {}
    s3 = r6.get("sec3_causal") or {}
    s4 = r6.get("sec4_matrix") or {}
    s5 = r6.get("sec5_sensitivity") or {}
    s6 = r6.get("sec6_resolution") or {}

    def _body_lines(sec: Dict[str, Any]) -> List[str]:
        out: List[str] = []
        lead = str(sec.get("lead") or "").strip()
        if lead:
            out.extend([lead, ""])
        for p in (sec.get("paragraphs") or []):
            ps = str(p or "").strip()
            if ps and ps != lead:
                out.extend([ps, ""])
        return out

    lines: List[str] = [
        f"# {title}",
        "",
        f"> **{stat}** — {insight}",
        "",
        (f"*Loka World Truth Ledger · {agents_n} 智能体 · {rounds_n} 轮*"
         if is_zh else f"*Loka World Truth Ledger · {agents_n} agents · {rounds_n} rounds*"),
        "",
        f"## 1. {s1.get('title') or ('核心裁决与假设边界' if is_zh else 'Executive Summary & Assumptions')}",
        "",
        *_body_lines(s1),
    ]

    assump = s1.get("assumptions") if isinstance(s1.get("assumptions"), dict) else {}
    items = assump.get("items") if isinstance(assump.get("items"), list) else []
    if items:
        lines.extend(["| 假设项 | 数值 | 来源 |" if is_zh else "| Assumption | Value | Source |", "| --- | --- | --- |"])
        for it in items:
            if isinstance(it, dict) and it.get("label"):
                lines.append(f"| {it.get('label', '')} | {it.get('value', '')} | `{it.get('source', 'estimate')}` |")
        lines.append("")

    lines.extend([
        f"## 2. {s2.get('title') or ('关键指标与核算拆解' if is_zh else 'Core Metrics & Verified Math')}",
        "",
        *_body_lines(s2),
    ])
    if bars:
        lines.extend(["| 方案 / 指标 | 核算结果 |" if is_zh else "| Option / Metric | Result |", "| --- | --- |"])
        for b in bars:
            lines.append(f"| {b.get('label', '')} | **{b.get('val', '')}** |")
        lines.append("")
    calcs = [c for c in (s2.get("calculations") or []) if isinstance(c, dict) and c.get("verified")]
    if calcs:
        lines.extend(["| 核验项 | 核验结果 |" if is_zh else "| Check | Verified Value |", "| --- | --- |"])
        for c in calcs:
            lines.append(f"| {c.get('label', '')} | **{c.get('display', '')}** |")
        lines.append("")

    lines.extend([
        f"## 3. {s3.get('title') or ('四步机制与单位经济' if is_zh else '4-Step Mechanism & Unit Economics')}",
        "",
        *_body_lines(s3),
    ])
    for st in (s3.get("steps") or []):
        if isinstance(st, dict):
            lines.append(f"- **{st.get('k', '')} · {st.get('title', '')}**：{st.get('desc', '')}" if is_zh
                         else f"- **{st.get('k', '')} · {st.get('title', '')}**: {st.get('desc', '')}")
    lines.append("")

    lines.extend([
        f"## 4. {s4.get('title') or ('利益相关方权重矩阵' if is_zh else 'Stakeholder Weight Matrix')}",
        "",
        *_body_lines(s4),
        "| 主体 | 权重 | 核心行为 | 关键约束 |" if is_zh else "| Stakeholder | Weight | Behavior | Constraints |",
        "| --- | --- | --- | --- |",
    ])
    for row in (s4.get("rows") or []):
        if isinstance(row, dict):
            lines.append(f"| {row.get('name', '')} | {row.get('weight', '')} | {row.get('behavior', '')} | {row.get('constraints', '')} |")
    lines.append("")

    for q_item in quotes[:3]:
        if isinstance(q_item, dict) and q_item.get("text"):
            lines.extend([f"> {q_item.get('name', '')} ({q_item.get('role', '')}): {q_item.get('text', '')}", ""])

    axis_lbl = str(s5.get("axis_label") or ("关键杠杆" if is_zh else "Key Lever"))
    lines.extend([
        f"## 5. {s5.get('title') or ('关键反转阈值与敏感度' if is_zh else 'Flip Thresholds & Sensitivity')}",
        "",
        *_body_lines(s5),
    ])
    for th in (s5.get("thresholds") or []):
        if isinstance(th, dict) and th.get("condition"):
            lines.append(f"- **{th.get('condition', '')}** -> {th.get('outcome', '')}")
    if s5.get("thresholds"):
        lines.append("")
    pts = s5.get("points") or []
    if pts:
        lines.extend([f"| {axis_lbl} | 结果 | 说明 |" if is_zh else f"| {axis_lbl} | Outcome | Note |", "| --- | --- | --- |"])
        for pt in pts:
            if isinstance(pt, dict):
                ax_val = pt.get("axis_value") or pt.get("axis") or f"{pt.get('pct', 0)}%"
                lines.append(f"| {ax_val} | **{pt.get('val', '')}** | {pt.get('note', '')} |")
        lines.append("")

    lines.extend([
        f"## 6. {s6.get('title') or ('本周行动清单与依据' if is_zh else 'Action Checklist & Sources')}",
        "",
        *_body_lines(s6),
    ])
    for i, act in enumerate((s6.get("actions") or []), 1):
        lines.append(f"{i}. {act}")
    sources = s6.get("sources") or s2.get("sources") or []
    if sources:
        lines.append("")
        for src in sources:
            if isinstance(src, dict) and src.get("url"):
                lines.append(f"- [{src.get('title') or src['url']}]({src['url']})")

    return "\n".join(lines).strip() + "\n"
