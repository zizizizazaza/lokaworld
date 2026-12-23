#!/usr/bin/env python3
"""5-Question Live A/B Benchmark: Direct DeepSeek Control vs Truth Ledger Treatment.

Modes:
  --mode control    Run 5 questions directly against DeepSeek (stdlib urllib.request,
                    concurrent via ThreadPoolExecutor) and save benchmark_control.json.
  --mode treatment  Run the same 5 questions through app.services.v2_truth_ledger
                    (run_truth_ledger_engine + truth_ledger_to_v2_verdict), run
                    automated sanity checks, and save benchmark_treatment.json.
  --mode report     Read both JSON caches and render a side-by-side Markdown report
                    to benchmark_5q_report.md.

Security:
  API keys are read from .env / environment variables and NEVER printed, logged,
  or written into JSON / Markdown artifacts.
"""

from __future__ import annotations

import argparse
import inspect
import json
import math
import os
import re
import sys
import threading
import time
import types
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Paths & Constants
# ---------------------------------------------------------------------------

SCRIPT_PATH = Path(__file__).resolve()
BACKEND_DIR = SCRIPT_PATH.parents[1]
REPO_ROOT = SCRIPT_PATH.parents[2]
ENV_PATH = REPO_ROOT / ".env"

DEFAULT_SCRATCH_DIR = Path(
    r"C:\Users\10693\.gemini\antigravity\brain\7bd482a5-989f-4e56-84c1-1d99bb0846a0\scratch"
)

CONTROL_FILENAME = "benchmark_control.json"
TREATMENT_FILENAME = "benchmark_treatment.json"
REPORT_FILENAME = "benchmark_5q_report.md"

# Q3 exact verifiable math:
# Option A: 300 subscribers in month 1, 90% monthly retention, 0 new subscribers, $29/mo, 6 months
# Exact continuous geometric sum: 300 * 29 * (1 - 0.9^6) / (1 - 0.9) = 40764.633
Q3_TRUE_OPT_A_EXACT = 300 * 29 * (1.0 - (0.9 ** 6)) / (1.0 - 0.9)  # 40764.633
Q3_TRUE_OPT_A_INT_ROUND = (300 + 270 + 243 + 219 + 197 + 177) * 29  # 40774.0
Q3_TRUE_OPT_A_INT_FLOOR = (300 + 270 + 243 + 218 + 196 + 176) * 29  # 40687.0
Q3_TRUE_OPT_B_EXACT = 150 * 29 * 6  # 26100.0
Q3_TRUE_DIFF_EXACT = Q3_TRUE_OPT_A_EXACT - Q3_TRUE_OPT_B_EXACT  # 14664.633
Q3_TRUE_DIFF_INT_ROUND = Q3_TRUE_OPT_A_INT_ROUND - Q3_TRUE_OPT_B_EXACT  # 14674.0
Q3_TRUE_DIFF_INT_FLOOR = Q3_TRUE_OPT_A_INT_FLOOR - Q3_TRUE_OPT_B_EXACT  # 14587.0


# ---------------------------------------------------------------------------
# 5 Diverse, High-Value Real-World Test Questions
# ---------------------------------------------------------------------------

BENCHMARK_QUESTIONS: List[Dict[str, Any]] = [
    {
        "id": "Q1_side_hustle",
        "label": "AI 副业三选一（$5,000 / 15h/周 / 12个月）",
        "scope": "personal",
        "expected_shape": "compare",
        "time_horizon": "12m",
        "question": (
            "如果我拿出 $5,000 每周兼职 15 小时做 AI 副业，"
            "Micro-SaaS、数字模板与 SMB 定制，12 个月后哪个最稳最赚？"
        ),
        "blueprint_params": {
            "budget": "$5,000",
            "weekly_time": "15h",
            "horizon": "12 months",
        },
        "control_param_note": "预算 $5,000，每周投入 15 小时，评估周期 12 个月。",
        "slots": {
            "event": "拿出 $5,000 预算、每周兼职 15 小时做 AI 副业",
            "target": "Micro-SaaS、数字模板与 SMB 定制",
            "metric": "12 个月净收益与正现金流稳健度",
            "horizon": "12 个月",
            "currency": "USD",
            "budget": "$5,000",
            "weekly_time": "15h",
            "plans": [
                {"label": "Micro-SaaS", "currency": "USD"},
                {"label": "数字模板", "currency": "USD"},
                {"label": "SMB 定制", "currency": "USD"},
            ],
        },
    },
    {
        "id": "Q2_buy_vs_rent",
        "label": "一线城市 100 万首付买房 vs 租房+指数定投（5年）",
        "scope": "personal",
        "expected_shape": "compare",
        "time_horizon": "5y",
        "question": (
            "手握 100 万现金首付，2026 年在一线城市立刻买房 vs 继续租房并将首付做稳健指数定投，"
            "5 年后净资产和生活弹性会怎样？"
        ),
        "blueprint_params": {
            "down_payment": "100万",
            "mortgage_rate": "3.1%",
            "rent": "6500元/月",
            "horizon": "5年",
        },
        "control_param_note": "首付 100万，房贷利率 3.1%，当前租金 6500元/月，评估周期 5年。",
        "slots": {
            "event": "手握 100 万现金首付（房贷利率 3.1%，租金 6500元/月），2026 年在一线城市置业或租房投资",
            "target": "立刻买房 vs 继续租房并将首付做稳健指数定投",
            "metric": "5 年后净资产与生活弹性",
            "horizon": "5 年",
            "currency": "CNY",
            "down_payment": "100万",
            "mortgage_rate": "3.1%",
            "rent": "6500元/月",
            "plans": [
                {"label": "立刻买房", "currency": "CNY"},
                {"label": "继续租房+首付稳健指数定投", "currency": "CNY"},
            ],
        },
    },
    {
        "id": "Q3_paywall_math",
        "label": "12 万粉付费墙 vs 免费引流卖模板（6个月精确算账）",
        "scope": "personal",
        "expected_shape": "compare",
        "time_horizon": "6m",
        "question": (
            "如果我的 12 万粉账号把 70% 内容改 $29/月付费墙"
            "（预计首月 300 人订阅、月续费率 90%、此后无新增）"
            "vs 免费引流每月卖 150 份 $29 模板，6 个月累计实收差多少？"
        ),
        "blueprint_params": {
            "followers": "12万",
            "paywall_ratio": "70%",
            "price": "$29",
            "initial_subscribers": "300",
            "monthly_retention": "90%",
            "new_subscribers_after_m1": "0",
            "template_monthly_sales": "150",
            "horizon": "6个月",
        },
        "control_param_note": (
            "首月 300 人按 $29/月订阅，月续费率 90%，此后无新增；"
            "对照方案为免费引流每月卖 150 份 $29 模板，周期 6 个月。"
        ),
        "slots": {
            "event": "12 万粉账号将 70% 内容改为 $29/月付费墙（首月 300 人、月续费率 90%、无新增）对比免费引流每月卖 150 份 $29 模板",
            "target": "$29/月付费墙 vs 免费引流卖 $29 模板",
            "metric": "6 个月累计实收差额（USD）",
            "horizon": "6 个月",
            "currency": "USD",
            "plans": [
                {"label": "$29/月付费墙", "currency": "USD"},
                {"label": "免费引流卖 $29 模板", "currency": "USD"},
            ],
        },
    },
    {
        "id": "Q4_hangzhou_petshop",
        "label": "杭州 25 万开社区宠物店 vs 居家上门喂猫+团购（12个月）",
        "scope": "personal",
        "expected_shape": "compare",
        "time_horizon": "12m",
        "question": (
            "我在杭州拿出 25 万预算开一家社区宠物洗护+寄养店，"
            "对比先在家做上门喂猫+团购引流，12 个月内哪种更不容易亏光本金？"
        ),
        "blueprint_params": {
            "city": "杭州",
            "budget": "25万",
            "horizon": "12个月",
        },
        "control_param_note": "城市杭州，启动预算 25 万人民币，评估周期 12 个月。",
        "slots": {
            "event": "在杭州拿出 25 万预算在宠物服务赛道创业",
            "target": "社区宠物洗护+寄养店 vs 在家做上门喂猫+团购引流",
            "metric": "12 个月本金安全度与回本概率",
            "horizon": "12 个月",
            "currency": "CNY",
            "city": "杭州",
            "budget": "25万",
            "plans": [
                {"label": "社区宠物洗护+寄养店", "currency": "CNY"},
                {"label": "在家做上门喂猫+团购引流", "currency": "CNY"},
            ],
        },
    },
    {
        "id": "Q5_robotaxi_world",
        "label": "一线城市 Robotaxi 12 个月替代 50% 出租车的二阶冲击",
        "scope": "world",
        "expected_shape": "delta",
        "time_horizon": "12m",
        "question": (
            "如果一线城市出租车在 12 个月内被 Robotaxi 替代 50%，"
            "对外卖骑手时薪和传统司机转岗会造成多大二阶冲击？"
        ),
        "blueprint_params": {
            "region": "一线城市",
            "replacement_rate": "50%",
            "horizon": "12个月",
        },
        "control_param_note": "一线城市范围，12 个月内出租车被 Robotaxi 替代 50%。",
        "slots": {
            "event": "一线城市出租车在 12 个月内被 Robotaxi 替代 50%",
            "target": "外卖骑手时薪与传统司机转岗",
            "metric": "外卖骑手时薪变化与传统司机转岗冲击幅度",
            "horizon": "12 个月",
            "region": "一线城市",
            "replacement_rate": "50%",
        },
    },
]

QUESTION_BY_ID: Dict[str, Dict[str, Any]] = {q["id"]: q for q in BENCHMARK_QUESTIONS}


# ---------------------------------------------------------------------------
# Pure-Stdlib .env Loader & Safe DeepSeek Client
# ---------------------------------------------------------------------------

def load_dotenv_file(env_path: Path = ENV_PATH, *, inject_environ: bool = False) -> Dict[str, str]:
    """Parse a .env file using pure stdlib without ever logging secret values."""
    parsed: Dict[str, str] = {}
    if not env_path.exists():
        return parsed
    for raw_line in env_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if not key:
            continue
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        parsed[key] = val
        if inject_environ and not os.environ.get(key):
            os.environ[key] = val
    return parsed


def resolve_llm_config(thinking_override: Optional[str] = None) -> Dict[str, Any]:
    """Resolve LLM_API_KEY, LLM_BASE_URL, LLM_MODEL_NAME safely from .env / env."""
    dotenv_vals = load_dotenv_file(ENV_PATH, inject_environ=False)

    def _get(name: str, default: str = "") -> str:
        v = os.environ.get(name)
        if v is not None and v.strip():
            return v.strip()
        dv = dotenv_vals.get(name, "")
        return dv.strip() if dv.strip() else default

    api_key = _get("LLM_API_KEY")
    base_url = _get("LLM_BASE_URL", "https://api.deepseek.com").rstrip("/")
    model = _get("LLM_MODEL_NAME", "deepseek-v4-flash")
    timeout = float(_get("LLM_TIMEOUT", "120"))
    thinking_mode = (thinking_override or _get("LLM_THINKING", "auto")).strip().lower()

    if base_url.endswith("/chat/completions"):
        endpoint_url = base_url
    else:
        endpoint_url = f"{base_url}/chat/completions"

    extra_body: Dict[str, Any] = {}
    if thinking_mode == "auto":
        if "deepseek" in base_url.lower():
            extra_body["thinking"] = {"type": "disabled"}
    elif thinking_mode in ("enabled", "disabled"):
        extra_body["thinking"] = {"type": thinking_mode}

    return {
        "api_key": api_key,
        "base_url": base_url,
        "endpoint_url": endpoint_url,
        "model": model,
        "timeout": timeout,
        "thinking_mode": thinking_mode,
        "extra_body": extra_body,
    }


def _safe_error_text(exc: BaseException) -> str:
    """Return a concise error message guaranteed to strip Bearer / sk- tokens."""
    msg = f"{type(exc).__name__}: {exc}"
    msg = re.sub(r"sk-[A-Za-z0-9_\-]{6,}", "sk-***REDACTED***", msg)
    msg = re.sub(r"Bearer\s+\S+", "Bearer ***REDACTED***", msg, flags=re.IGNORECASE)
    return msg


def call_deepseek_stdlib(
    cfg: Dict[str, Any],
    *,
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.35,
    max_tokens: int = 3000,
    retries: int = 2,
    response_format: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Call OpenAI-compatible DeepSeek chat completions using pure stdlib urllib.request."""
    api_key = cfg.get("api_key") or ""
    if not api_key:
        raise RuntimeError("LLM_API_KEY is not configured in .env or environment.")

    payload: Dict[str, Any] = {
        "model": cfg["model"],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    if response_format:
        payload["response_format"] = response_format
    if cfg.get("extra_body"):
        payload.update(cfg["extra_body"])

    body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
        "User-Agent": "LokaTruthLedgerBenchmark/1.0",
    }

    last_err: Optional[str] = None
    t0 = time.perf_counter()
    for attempt in range(retries + 1):
        req = urllib.request.Request(
            cfg["endpoint_url"],
            data=body_bytes,
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=cfg["timeout"]) as resp:
                status = getattr(resp, "status", 200)
                raw = resp.read().decode("utf-8", errors="replace")
            elapsed = round(time.perf_counter() - t0, 3)
            data = json.loads(raw)
            choices = data.get("choices") or []
            msg = choices[0].get("message") if choices else {}
            content = (msg or {}).get("content") or ""
            reasoning = (msg or {}).get("reasoning_content") or ""
            finish_reason = choices[0].get("finish_reason") if choices else None
            usage = data.get("usage") or {}
            return {
                "ok": True,
                "http_status": status,
                "model": data.get("model") or cfg["model"],
                "latency_sec": elapsed,
                "content": content,
                "reasoning_content": reasoning,
                "finish_reason": finish_reason,
                "usage": {
                    "prompt_tokens": int(usage.get("prompt_tokens") or 0),
                    "completion_tokens": int(usage.get("completion_tokens") or 0),
                    "total_tokens": int(usage.get("total_tokens") or 0),
                },
                "error": None,
            }
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8", errors="replace")[:400]
            except Exception:
                pass
            last_err = _safe_error_text(RuntimeError(f"HTTP {e.code}: {err_body}"))
            if e.code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(2.0 * (attempt + 1))
                continue
            break
        except Exception as e:
            last_err = _safe_error_text(e)
            if attempt < retries:
                time.sleep(2.0 * (attempt + 1))
                continue
            break

    elapsed = round(time.perf_counter() - t0, 3)
    return {
        "ok": False,
        "http_status": None,
        "model": cfg["model"],
        "latency_sec": elapsed,
        "content": "",
        "reasoning_content": "",
        "finish_reason": None,
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        "error": last_err or "Unknown HTTP error",
    }


# ---------------------------------------------------------------------------
# Automated Sanity Checks
# ---------------------------------------------------------------------------

_PENDING_VERIFY_RE = re.compile(
    r"待核验|待验证|待补充|待确认数据|pending[_\s-]?verify|\bTBD\b|\bTODO\b|\[\s*待[^\]]{0,12}\]",
    re.IGNORECASE,
)

_NEG_WIN_RATE_TEXT_RE = re.compile(
    r"(?:综合胜率|胜率|正现金流概率|达标概率|成功概率|存活概率|存活率|通过率|续费率|win\s*rate|probability)"
    r"(?:被压至|压至|降至|为|是|约|达|[:：\s]{1,4})"
    r"[-−]\s*\d+(?:\.\d+)?\s*[%％]",
    re.IGNORECASE,
)

_PROB_LABEL_RE = re.compile(
    r"胜率|概率|存活率|通过率|续费率|正现金流|win\s*rate|probability|survival",
    re.IGNORECASE,
)

_JARGON_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("压力指数", re.compile(r"压力指数")),
    ("极端护盘", re.compile(r"极端护盘")),
    ("拐点轮次", re.compile(r"拐点轮次")),
    ("剪刀差", re.compile(r"剪刀差")),
    ("溢出效应", re.compile(r"溢出效应")),
    ("中等对冲", re.compile(r"中等对冲")),
    ("无干预基准", re.compile(r"无干预基准")),
    ("权衡成本", re.compile(r"权衡成本")),
    ("IO/CGE模型黑话", re.compile(r"IO\s*[、,/]\s*CGE|\b(?:IO|CGE)\s*(?:模型|求解器)|投入产出(?:与|和)一般均衡", re.IGNORECASE)),
    ("pressure index", re.compile(r"\bpressure\s+index\b", re.IGNORECASE)),
    ("spillover", re.compile(r"\bspillover\b", re.IGNORECASE)),
    ("inflection round", re.compile(r"\binflection\s+round\b", re.IGNORECASE)),
    ("liquidity buffer", re.compile(r"\bliquidity\s+buffer\b", re.IGNORECASE)),
    ("prompt leak", re.compile(r"system\s+prompt|show\s+what\s+simulated|ignore\s+(?:all\s+|the\s+)?previous", re.IGNORECASE)),
]


def _flatten_strings(obj: Any, *, skip_keys: Optional[set] = None) -> List[str]:
    """Recursively collect string values from nested dict/list, skipping debug keys."""
    out: List[str] = []
    skips = skip_keys or set()
    if isinstance(obj, str):
        if obj.strip():
            out.append(obj)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if k in skips:
                continue
            out.extend(_flatten_strings(v, skip_keys=skips))
    elif isinstance(obj, (list, tuple)):
        for item in obj:
            out.extend(_flatten_strings(item, skip_keys=skips))
    return out


def _extract_all_numbers(text: str) -> List[float]:
    """Extract numeric values from text, handling commas, $, and Chinese 万/千 units."""
    nums: List[float] = []
    if not text:
        return nums

    # Normalize full-width digits / commas / minus signs
    norm = (
        text.replace("，", ",")
        .replace("−", "-")
        .replace("—", "-")
        .replace("＄", "$")
    )

    # Match numbers with optional Chinese scale suffix (万 / 千)
    pattern = re.compile(r"(?<![A-Za-z0-9_])(-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d+(?:\.\d+)?)\s*(万|千)?")
    for m in pattern.finditer(norm):
        raw_num = m.group(1).replace(",", "")
        unit = m.group(2)
        try:
            val = float(raw_num)
        except ValueError:
            continue
        if not math.isfinite(val):
            continue
        if unit == "万":
            val *= 10000.0
        elif unit == "千":
            val *= 1000.0
        nums.append(val)
        if val < 0:
            nums.append(abs(val))
    return nums


def check_q3_math(text: str, *, headline_text: str = "") -> Dict[str, Any]:
    """Verify Q3 paywall vs template 6-month cumulative revenue math.

    Exact continuous geometric sum:
      Option A = 300 * 29 * (1 - 0.9^6) / (1 - 0.9) = $40,764.633
      Option B = 150 * 29 * 6                       = $26,100.00
      Diff     = Option A - Option B                = +$14,664.633

    Integer-subscriber variants (still mathematically legitimate):
      Rounded per month: 1,406 sub-months * $29 = $40,774 (diff +$14,674)
      Floored per month: 1,403 sub-months * $29 = $40,687 (diff +$14,587)
    """
    nums = _extract_all_numbers(text)

    def _closest(pool: List[float], target: float) -> Tuple[Optional[float], Optional[float]]:
        if not pool:
            return None, None
        best = min(pool, key=lambda x: abs(x - target))
        return round(best, 3), round(abs(best - target), 3)

    closest_a, err_a = _closest(nums, Q3_TRUE_OPT_A_EXACT)
    closest_b, err_b = _closest(nums, Q3_TRUE_OPT_B_EXACT)
    closest_diff, err_diff = _closest(nums, Q3_TRUE_DIFF_EXACT)

    # Tolerance: ±$100 covers exact continuous ($40,764.63), int-rounded ($40,774),
    # int-floored ($40,687), and 3-4 sig-fig rounded ($40,765 / $40,800 / 4.08万).
    opt_a_ok = err_a is not None and err_a <= 100.0
    opt_b_ok = err_b is not None and err_b <= 15.0
    diff_ok = err_diff is not None and err_diff <= 100.0

    # Strict continuous match (±$5 of exact geometric formula)
    strict_a = err_a is not None and err_a <= 5.0
    strict_b = err_b is not None and err_b <= 1.0
    strict_diff = err_diff is not None and err_diff <= 5.0

    # Integer-rounded match (±$2 of $40,774 / $14,674)
    int_round_a = any(abs(x - Q3_TRUE_OPT_A_INT_ROUND) <= 2.0 for x in nums)
    int_round_diff = any(abs(x - Q3_TRUE_DIFF_INT_ROUND) <= 2.0 for x in nums)

    # Check whether the headline / opening verdict itself matches the true math
    # (catches autoregressive LLMs that hallucinate a wrong headline before computing a table)
    head_src = headline_text.strip() if headline_text else (text or "")[:360]
    head_nums = _extract_all_numbers(head_src)
    head_a, head_err_a = _closest(head_nums, Q3_TRUE_OPT_A_EXACT)
    head_diff, head_err_diff = _closest(head_nums, Q3_TRUE_DIFF_EXACT)
    headline_has_large_claim = any(x >= 10000.0 for x in head_nums)
    headline_consistent = (
        not headline_has_large_claim
        or (head_err_diff is not None and head_err_diff <= 100.0)
        or (head_err_a is not None and head_err_a <= 100.0)
    )

    return {
        "accurate": bool(opt_a_ok and opt_b_ok and diff_ok),
        "headline_consistent": bool(headline_consistent),
        "strict_continuous_accurate": bool(strict_a and strict_b and strict_diff),
        "int_rounded_accurate": bool(int_round_a and opt_b_ok and int_round_diff),
        "expected": {
            "option_a_continuous": round(Q3_TRUE_OPT_A_EXACT, 2),
            "option_a_int_rounded": Q3_TRUE_OPT_A_INT_ROUND,
            "option_b": Q3_TRUE_OPT_B_EXACT,
            "diff_continuous": round(Q3_TRUE_DIFF_EXACT, 2),
            "diff_int_rounded": Q3_TRUE_DIFF_INT_ROUND,
        },
        "observed": {
            "closest_option_a": closest_a,
            "abs_err_option_a": err_a,
            "closest_option_b": closest_b,
            "abs_err_option_b": err_b,
            "closest_diff": closest_diff,
            "abs_err_diff": err_diff,
            "headline_closest_a": head_a,
            "headline_closest_diff": head_diff,
        },
        "checks": {
            "option_a_within_100": opt_a_ok,
            "option_b_within_15": opt_b_ok,
            "diff_within_100": diff_ok,
            "headline_consistent": bool(headline_consistent),
        },
    }


def _extract_cohort_weights(verdict: Dict[str, Any], ledger: Optional[Dict[str, Any]] = None) -> Tuple[Optional[bool], Optional[float], List[float]]:
    """Inspect stakeholder/cohort weights and verify they sum to 100% (±1%)."""
    candidate_lists: List[List[Any]] = []
    if isinstance(verdict, dict):
        if isinstance(verdict.get("cohorts"), list) and verdict["cohorts"]:
            candidate_lists.append(verdict["cohorts"])
        zh = verdict.get("zh") if isinstance(verdict.get("zh"), dict) else {}
        if isinstance(zh.get("cohorts"), list) and zh["cohorts"]:
            candidate_lists.append(zh["cohorts"])
        r6 = verdict.get("report6") if isinstance(verdict.get("report6"), dict) else {}
        sec4 = r6.get("sec4_matrix") if isinstance(r6.get("sec4_matrix"), dict) else {}
        if isinstance(sec4.get("rows"), list) and sec4["rows"]:
            candidate_lists.append(sec4["rows"])
    if isinstance(ledger, dict):
        inner = ledger.get("ledger") if isinstance(ledger.get("ledger"), dict) else ledger
        for src in (ledger, inner):
            for key in ("stakeholders_zh", "stakeholders", "cohorts", "audiences", "groups"):
                val = src.get(key)
                if isinstance(val, list) and val:
                    candidate_lists.append(val)

    for rows in candidate_lists:
        weights: List[float] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            raw_w = None
            for k in ("weight_pct", "share_pct", "share", "weight", "w", "pct"):
                if k in row and row[k] is not None and str(row[k]).strip() != "":
                    raw_w = row[k]
                    break
            if raw_w is None:
                continue
            if isinstance(raw_w, (int, float)):
                val = float(raw_w)
                weights.append(val * 100.0 if 0 < val <= 1.0 else val)
            else:
                m = re.search(r"(\d+(?:\.\d+)?)\s*[%％]", str(raw_w))
                if m:
                    weights.append(float(m.group(1)))
                else:
                    m2 = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*", str(raw_w))
                    if m2:
                        val = float(m2.group(1))
                        weights.append(val * 100.0 if 0 < val <= 1.0 else val)
        if weights:
            total = round(sum(weights), 2)
            return (abs(total - 100.0) <= 1.0), total, weights

    return False, None, []


def _check_standalone_article(verdict: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
    """Verify verdict contains a genuine standalone editorial article (not a stitched stub)."""
    if not isinstance(verdict, dict):
        return False, {"reason": "no_verdict"}
    article = verdict.get("article")
    if not isinstance(article, dict):
        zh = verdict.get("zh") if isinstance(verdict.get("zh"), dict) else {}
        article = zh.get("article")
    if not isinstance(article, dict):
        return False, {"reason": "missing_article"}

    title = str(article.get("title") or "").strip()
    lead = str(article.get("lead") or "").strip()
    closing = str(article.get("closing") or article.get("hook") or "").strip()
    source = str(article.get("source") or "").strip().lower()
    raw_sections = article.get("sections") or []
    valid_sections = []
    for s in raw_sections:
        if not isinstance(s, dict):
            continue
        sec_h = str(s.get("heading") or s.get("h") or "").strip()
        sec_b = str(s.get("body") or s.get("b") or "").strip()
        bullets = [str(x).strip() for x in (s.get("bullets") or []) if str(x).strip()]
        if sec_h and sec_b:
            valid_sections.append((sec_h, sec_b, bullets))
    total_chars = (
        len(title)
        + len(lead)
        + len(closing)
        + sum(len(h) + len(b) + sum(len(x) for x in bl) for h, b, bl in valid_sections)
    )

    # Check if article lead merely duplicates report6 sec1 lead verbatim
    r6 = verdict.get("report6") if isinstance(verdict.get("report6"), dict) else {}
    sec1_lead = str((r6.get("sec1_summary") or {}).get("lead") or "").strip() if isinstance(r6.get("sec1_summary"), dict) else ""
    duplicates_sec1 = bool(lead and sec1_lead and lead == sec1_lead)

    is_fallback = source in ("brief", "fallback", "template", "stitched")
    passed = (
        bool(title)
        and bool(lead)
        and len(valid_sections) >= 2
        and total_chars >= 400
        and not is_fallback
        and not duplicates_sec1
    )
    return passed, {
        "has_title": bool(title),
        "has_lead": bool(lead),
        "has_closing": bool(closing),
        "section_count": len(valid_sections),
        "total_chars": total_chars,
        "source": source or "generated",
        "duplicates_sec1_lead": duplicates_sec1,
    }


def _check_negative_win_rate(verdict: Optional[Dict[str, Any]], user_text: str) -> Tuple[bool, List[str]]:
    """Detect negative win rates / probabilities in both structured fields and prose."""
    hits: List[str] = []
    for m in _NEG_WIN_RATE_TEXT_RE.finditer(user_text or ""):
        hits.append(m.group(0))

    if isinstance(verdict, dict):
        metric_blob = json.dumps(verdict.get("metric") or "", ensure_ascii=False)
        stat_str = str(verdict.get("stat") or "").strip()
        if _PROB_LABEL_RE.search(metric_blob) and re.match(r"^[-−]\s*\d", stat_str):
            hits.append(f"stat={stat_str} (metric={metric_blob[:40]})")
        for bar in verdict.get("bars") or []:
            if not isinstance(bar, dict):
                continue
            label = str(bar.get("label") or bar.get("name") or "")
            val_str = str(bar.get("val") or bar.get("value") or "")
            if (_PROB_LABEL_RE.search(label) or _PROB_LABEL_RE.search(metric_blob)) and re.match(r"^[-−]\s*\d", val_str.strip()):
                hits.append(f"bar[{label}]={val_str}")

    return bool(hits), hits[:10]


def run_sanity_checks(
    question_id: str,
    *,
    raw_text: str = "",
    verdict: Optional[Dict[str, Any]] = None,
    ledger: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Run the 6 automated sanity checks (+ rich diagnostics)."""
    if verdict is not None:
        # User-facing text only (skip internal/debug blobs for jargon check)
        skip_internal = {"econ_quant", "models_used", "debug", "raw_llm", "trace", "usage", "meta"}
        user_facing_strings = _flatten_strings(verdict, skip_keys=skip_internal)
        user_text = "\n".join(user_facing_strings)
        full_math_text = user_text + "\n" + "\n".join(_flatten_strings(ledger or {}))
    else:
        user_text = raw_text or ""
        full_math_text = user_text

    # 1. has_pending_verify
    pending_hits = _PENDING_VERIFY_RE.findall(user_text)
    if isinstance(verdict, dict):
        stat_val = str(verdict.get("stat") or "").strip().upper()
        if stat_val in ("", "N/A", "TBD", "--", "?"):
            pending_hits.append(f"stat={stat_val or '<empty>'}")
    has_pending_verify = bool(pending_hits)

    # 2. has_negative_win_rate
    has_negative_win_rate, neg_hits = _check_negative_win_rate(verdict, user_text)

    # 3. weights_sum_100 (None for free-form Control text)
    if verdict is not None or ledger is not None:
        weights_ok, weights_sum, weights_list = _extract_cohort_weights(verdict or {}, ledger)
    else:
        weights_ok, weights_sum, weights_list = None, None, []

    # 4. q3_math_accurate (only for Q3_paywall_math)
    if question_id == "Q3_paywall_math":
        headline_text = ""
        if isinstance(verdict, dict):
            headline_text = " ".join(
                str(verdict.get(k) or "") for k in ("stat", "title", "insight", "sub")
            )
        q3_detail = check_q3_math(full_math_text, headline_text=headline_text)
        q3_math_accurate: Optional[bool] = q3_detail["accurate"]
    else:
        q3_detail = None
        q3_math_accurate = None

    # 5. has_standalone_article (None for Control)
    if verdict is not None:
        has_standalone_article, article_detail = _check_standalone_article(verdict)
    else:
        has_standalone_article, article_detail = None, None

    # 6. has_jargon_leak
    jargon_hits: List[str] = []
    for name, pat in _JARGON_PATTERNS:
        if pat.search(user_text):
            jargon_hits.append(name)
    has_jargon_leak = bool(jargon_hits)

    return {
        "has_pending_verify": has_pending_verify,
        "has_negative_win_rate": has_negative_win_rate,
        "weights_sum_100": weights_ok,
        "q3_math_accurate": q3_math_accurate,
        "has_standalone_article": has_standalone_article,
        "has_jargon_leak": has_jargon_leak,
        "diagnostics": {
            "pending_hits": pending_hits[:10],
            "negative_win_rate_hits": neg_hits,
            "weights_sum_value": weights_sum,
            "weights_list": weights_list,
            "q3_math_detail": q3_detail,
            "article_detail": article_detail,
            "jargon_hits": jargon_hits,
        },
    }


# ---------------------------------------------------------------------------
# Mode 1: Control (Direct DeepSeek Baseline)
# ---------------------------------------------------------------------------

CONTROL_SYSTEM_PROMPT = (
    "你是一位严谨的商业分析、财务测算与决策顾问。"
    "请直接回答用户的现实决策问题，用清晰的结构给出："
    "1) 一句话明确结论；"
    "2) 关键假设与完整量化算账过程（列出算式和中间数字）；"
    "3) 各方案或受影响群体的核心对比；"
    "4) 主要风险边界与改变决策的止损/切换条件；"
    "5) 接下来可直接落地的第一步行动。"
    "全程使用中文输出，说人话，不要敷衍。"
)


def _build_control_user_prompt(q: Dict[str, Any]) -> str:
    prompt = q["question"]
    note = q.get("control_param_note")
    if note:
        prompt += f"\n\n已知参数：{note}"
    return prompt


def _run_single_control(q: Dict[str, Any], cfg: Dict[str, Any], max_tokens: int) -> Dict[str, Any]:
    user_prompt = _build_control_user_prompt(q)
    res = call_deepseek_stdlib(
        cfg,
        system_prompt=CONTROL_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        temperature=0.35,
        max_tokens=max_tokens,
    )
    content = res.get("content") or ""
    sanity = run_sanity_checks(q["id"], raw_text=content)
    return {
        "id": q["id"],
        "label": q["label"],
        "scope": q["scope"],
        "expected_shape": q["expected_shape"],
        "time_horizon": q["time_horizon"],
        "question": q["question"],
        "blueprint_params": q["blueprint_params"],
        "prompt_sent": user_prompt,
        "ok": res["ok"],
        "error": res["error"],
        "model": res["model"],
        "latency_sec": res["latency_sec"],
        "llm_calls": 1,
        "usage": res["usage"],
        "finish_reason": res["finish_reason"],
        "output_chars": len(content),
        "output_text": content,
        "sanity": sanity,
    }


def run_control_mode(
    out_dir: Path,
    *,
    question_ids: Optional[List[str]] = None,
    workers: int = 5,
    max_tokens: int = 3000,
    thinking: Optional[str] = None,
) -> Path:
    cfg = resolve_llm_config(thinking_override=thinking)
    if not cfg["api_key"]:
        raise SystemExit("ERROR: LLM_API_KEY not found in .env or environment.")

    selected = [q for q in BENCHMARK_QUESTIONS if not question_ids or q["id"] in question_ids]
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / CONTROL_FILENAME

    print(
        f"[Control] Running {len(selected)} questions concurrently "
        f"(model={cfg['model']}, thinking={cfg['thinking_mode']}, workers={min(workers, len(selected))})..."
    )
    wall_t0 = time.perf_counter()
    results_by_id: Dict[str, Dict[str, Any]] = {}

    with ThreadPoolExecutor(max_workers=min(workers, len(selected))) as pool:
        futs = {pool.submit(_run_single_control, q, cfg, max_tokens): q["id"] for q in selected}
        for fut in as_completed(futs):
            qid = futs[fut]
            item = fut.result()
            results_by_id[qid] = item
            status = "OK" if item["ok"] else f"ERR({item['error']})"
            extra = ""
            if qid == "Q3_paywall_math":
                q3d = item["sanity"]["diagnostics"]["q3_math_detail"]
                obs = q3d["observed"]
                extra = (
                    f" | Q3_math={'PASS' if q3d['accurate'] else 'FAIL'} "
                    f"(strict={'PASS' if q3d['strict_continuous_accurate'] else 'FAIL'}, "
                    f"A={obs['closest_option_a']}, B={obs['closest_option_b']}, diff={obs['closest_diff']})"
                )
            print(
                f"  - {qid}: {status} | {item['latency_sec']:.2f}s | "
                f"{item['output_chars']} chars | tokens={item['usage']['total_tokens']}{extra}"
            )

    wall_elapsed = round(time.perf_counter() - wall_t0, 3)
    ordered_results = [results_by_id[q["id"]] for q in selected]

    payload = {
        "mode": "control",
        "engine": "direct_deepseek",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "model": cfg["model"],
        "base_url": cfg["base_url"],
        "thinking_mode": cfg["thinking_mode"],
        "wall_time_sec": wall_elapsed,
        "summary": {
            "total_questions": len(ordered_results),
            "succeeded": sum(1 for r in ordered_results if r["ok"]),
            "avg_latency_sec": round(
                sum(r["latency_sec"] for r in ordered_results) / max(1, len(ordered_results)), 3
            ),
            "total_llm_calls": sum(r["llm_calls"] for r in ordered_results),
            "total_tokens": sum(r["usage"]["total_tokens"] for r in ordered_results),
        },
        "results": ordered_results,
    }

    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[Control] Saved results to {out_path} (wall={wall_elapsed:.2f}s)")
    return out_path


# ---------------------------------------------------------------------------
# Mode 2: Treatment (Truth Ledger Engine)
# ---------------------------------------------------------------------------

def _import_truth_ledger_module():
    """Import app.services.v2_truth_ledger cleanly (with lightweight shim if Flask is absent)."""
    load_dotenv_file(ENV_PATH, inject_environ=True)
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))

    try:
        from app.services import v2_truth_ledger  # type: ignore
        return v2_truth_ledger
    except ModuleNotFoundError as exc:
        # Mirror backend/scripts/evaluate_v2.py: avoid loading Flask app/__init__.py
        # when running in a lightweight Python environment without Flask installed.
        if exc.name == "app.services.v2_truth_ledger" or "v2_truth_ledger" in str(exc):
            raise
        for name in ("app", "app.services", "app.utils"):
            if name not in sys.modules:
                pkg = types.ModuleType(name)
                pkg.__path__ = [str(BACKEND_DIR / name.replace(".", "/"))]
                sys.modules[name] = pkg
        from app.services import v2_truth_ledger  # type: ignore
        return v2_truth_ledger


class _CountedStdlibLlmFn:
    """Thread-safe stdlib DeepSeek callable with exact call & token accounting."""

    def __init__(self, cfg: Dict[str, Any], *, temperature: float = 0.25, max_tokens: int = 6500):
        self.cfg = cfg
        self.default_temperature = temperature
        self.default_max_tokens = max_tokens
        self._lock = threading.Lock()
        self.calls = 0
        self.failures = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.total_tokens = 0
        self.call_latencies: List[float] = []
        self.finish_reasons: List[Optional[str]] = []

    def __call__(
        self,
        system: str,
        user: str,
        *,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        **_kwargs: Any,
    ) -> str:
        want_json = "strict json" in (system or "").lower()
        res = call_deepseek_stdlib(
            self.cfg,
            system_prompt=system,
            user_prompt=user,
            temperature=self.default_temperature if temperature is None else temperature,
            max_tokens=self.default_max_tokens if max_tokens is None else max_tokens,
            response_format={"type": "json_object"} if want_json else None,
        )
        with self._lock:
            self.calls += 1
            self.call_latencies.append(res["latency_sec"])
            self.finish_reasons.append(res.get("finish_reason"))
            if not res["ok"]:
                self.failures += 1
            usage = res.get("usage") or {}
            self.prompt_tokens += int(usage.get("prompt_tokens") or 0)
            self.completion_tokens += int(usage.get("completion_tokens") or 0)
            self.total_tokens += int(usage.get("total_tokens") or 0)
        if not res["ok"]:
            raise RuntimeError(res["error"] or "DeepSeek stdlib call failed")
        return res["content"]

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "calls": self.calls,
                "failures": self.failures,
                "prompt_tokens": self.prompt_tokens,
                "completion_tokens": self.completion_tokens,
                "total_tokens": self.total_tokens,
                "call_latencies_sec": list(self.call_latencies),
                "finish_reasons": list(self.finish_reasons),
            }


def _call_with_signature_adaptation(
    fn: Callable[..., Any],
    candidates: Dict[str, Any],
    positional_fallback: Tuple[Any, ...] = (),
) -> Any:
    """Invoke fn passing only the keyword arguments accepted by its signature."""
    sig = inspect.signature(fn)
    params = sig.parameters
    accepts_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    kwargs: Dict[str, Any] = {}

    for name, param in params.items():
        if param.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
            continue
        if name in candidates and candidates[name] is not None:
            kwargs[name] = candidates[name]

    if accepts_var_kw:
        for key in ("scope", "slots", "time_horizon"):
            if key in candidates and key not in kwargs and candidates[key] is not None:
                kwargs[key] = candidates[key]

    if kwargs:
        return fn(**kwargs)
    return fn(*positional_fallback)


def _extract_treatment_usage(
    ledger: Any,
    verdict: Any,
    counted_llm: Optional[_CountedStdlibLlmFn],
) -> Dict[str, Any]:
    """Extract LLM call count and token usage from Truth Ledger output or wrapper."""
    if counted_llm is not None and counted_llm.calls > 0:
        snap = counted_llm.snapshot()
        return {
            "llm_calls": snap["calls"],
            "failures": snap["failures"],
            "prompt_tokens": snap["prompt_tokens"],
            "completion_tokens": snap["completion_tokens"],
            "total_tokens": snap["total_tokens"],
            "source": "counted_stdlib_llm",
        }

    for container in (ledger, verdict):
        if not isinstance(container, dict):
            continue
        for key in ("metrics", "meta", "usage", "telemetry", "stats", "truth_ledger_meta"):
            sub = container.get(key)
            if not isinstance(sub, dict):
                continue
            calls = (
                sub.get("llm_calls")
                or sub.get("call_count")
                or sub.get("requests")
                or (sub.get("chat") or {}).get("requests")
            )
            if calls is not None:
                chat = sub.get("chat") if isinstance(sub.get("chat"), dict) else sub
                return {
                    "llm_calls": int(calls),
                    "failures": int(chat.get("failures") or 0),
                    "prompt_tokens": int(chat.get("prompt_tokens") or chat.get("input_tokens") or 0),
                    "completion_tokens": int(chat.get("completion_tokens") or chat.get("output_tokens") or 0),
                    "total_tokens": int(chat.get("total_tokens") or 0),
                    "source": f"container.{key}",
                }
        if container.get("llm_calls") is not None:
            return {
                "llm_calls": int(container["llm_calls"]),
                "failures": 0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
                "source": "container.llm_calls",
            }

    return {
        "llm_calls": None,
        "failures": 0,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "source": "unknown",
    }


def _run_single_treatment(
    q: Dict[str, Any],
    mod: Any,
    cfg: Dict[str, Any],
    *,
    force_stdlib_llm: bool = False,
) -> Dict[str, Any]:
    run_engine = getattr(mod, "run_truth_ledger_engine")
    to_verdict = getattr(mod, "truth_ledger_to_v2_verdict")

    # Note: v2_truth_ledger has its own zero-dependency urllib caller (make_truth_llm_fn).
    # Only inject our counted stdlib llm_fn when --force-stdlib-llm is requested (for token counts).
    engine_sig = inspect.signature(run_engine)
    counted_llm: Optional[_CountedStdlibLlmFn] = None
    if "llm_fn" in engine_sig.parameters and force_stdlib_llm:
        counted_llm = _CountedStdlibLlmFn(cfg, temperature=0.25, max_tokens=6500)

    t0 = time.perf_counter()
    ledger: Any = None
    verdict: Any = None
    error: Optional[str] = None
    engine_sec = 0.0
    adapter_sec = 0.0

    try:
        engine_candidates = {
            "question": q["question"],
            "prompt": q["question"],
            "scope": q["scope"],
            "slots": q["slots"],
            "blueprint": q["blueprint_params"],
            "blueprint_params": q["blueprint_params"],
            "params": q["blueprint_params"],
            "time_horizon": q["time_horizon"],
            "horizon": q["time_horizon"],
            "llm_fn": counted_llm,
            "project_id": f"bench_{q['id']}",
            "lang": "zh",
        }
        ledger = _call_with_signature_adaptation(
            run_engine, engine_candidates, positional_fallback=(q["question"],)
        )
        t1 = time.perf_counter()
        engine_sec = round(t1 - t0, 3)

        verdict_candidates = {
            "engine_result": ledger,
            "ledger": ledger,
            "truth_ledger": ledger,
            "result": ledger,
            "data": ledger,
            "project_id": f"bench_{q['id']}",
            "question": q["question"],
            "scope": q["scope"],
            "slots": q["slots"],
            "time_horizon": q["time_horizon"],
        }
        verdict = _call_with_signature_adaptation(
            to_verdict, verdict_candidates, positional_fallback=(ledger,)
        )
        t2 = time.perf_counter()
        adapter_sec = round(t2 - t1, 3)
    except Exception as exc:
        error = _safe_error_text(exc)

    total_sec = round(time.perf_counter() - t0, 3)
    ok = error is None and isinstance(verdict, dict)
    usage = _extract_treatment_usage(ledger, verdict, counted_llm)
    sanity = (
        run_sanity_checks(
            q["id"],
            verdict=verdict if isinstance(verdict, dict) else {},
            ledger=ledger if isinstance(ledger, dict) else {},
        )
        if ok
        else {
            "has_pending_verify": True,
            "has_negative_win_rate": False,
            "weights_sum_100": False,
            "q3_math_accurate": False if q["id"] == "Q3_paywall_math" else None,
            "has_standalone_article": False,
            "has_jargon_leak": False,
            "diagnostics": {"error": error},
        }
    )

    return {
        "id": q["id"],
        "label": q["label"],
        "scope": q["scope"],
        "expected_shape": q["expected_shape"],
        "time_horizon": q["time_horizon"],
        "question": q["question"],
        "blueprint_params": q["blueprint_params"],
        "ok": ok,
        "error": error,
        "latency_sec": total_sec,
        "engine_latency_sec": engine_sec,
        "adapter_latency_sec": adapter_sec,
        "llm_calls": usage["llm_calls"],
        "usage": {
            "prompt_tokens": usage["prompt_tokens"],
            "completion_tokens": usage["completion_tokens"],
            "total_tokens": usage["total_tokens"],
            "failures": usage["failures"],
            "source": usage["source"],
            "finish_reasons": counted_llm.snapshot()["finish_reasons"] if counted_llm is not None else [],
        },
        "fallbacks": (ledger.get("metrics") or {}).get("fallbacks") if isinstance(ledger, dict) else None,
        "sanity": sanity,
        "ledger": ledger,
        "verdict": verdict,
    }


def run_treatment_mode(
    out_dir: Path,
    *,
    question_ids: Optional[List[str]] = None,
    workers: int = 5,
    thinking: Optional[str] = None,
    force_stdlib_llm: bool = False,
) -> Path:
    cfg = resolve_llm_config(thinking_override=thinking)
    mod = _import_truth_ledger_module()
    if not hasattr(mod, "run_truth_ledger_engine") or not hasattr(mod, "truth_ledger_to_v2_verdict"):
        raise SystemExit(
            "ERROR: app.services.v2_truth_ledger must expose "
            "`run_truth_ledger_engine` and `truth_ledger_to_v2_verdict`."
        )

    selected = [q for q in BENCHMARK_QUESTIONS if not question_ids or q["id"] in question_ids]
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / TREATMENT_FILENAME

    print(
        f"[Treatment] Running {len(selected)} questions concurrently through Truth Ledger "
        f"(model={cfg['model']}, workers={min(workers, len(selected))})..."
    )
    wall_t0 = time.perf_counter()
    results_by_id: Dict[str, Dict[str, Any]] = {}

    with ThreadPoolExecutor(max_workers=min(workers, len(selected))) as pool:
        futs = {
            pool.submit(_run_single_treatment, q, mod, cfg, force_stdlib_llm=force_stdlib_llm): q["id"]
            for q in selected
        }
        for fut in as_completed(futs):
            qid = futs[fut]
            item = fut.result()
            results_by_id[qid] = item
            s = item["sanity"]
            status = "OK" if item["ok"] else f"ERR({item['error']})"
            verdict_stat = (item.get("verdict") or {}).get("stat") if isinstance(item.get("verdict"), dict) else ""
            print(
                f"  - {qid}: {status} | {item['latency_sec']:.2f}s | calls={item['llm_calls']} | "
                f"stat={verdict_stat!r} | pending={s['has_pending_verify']} | "
                f"neg_wr={s['has_negative_win_rate']} | w100={s['weights_sum_100']} | "
                f"article={s['has_standalone_article']} | jargon={s['has_jargon_leak']}"
                + (f" | q3_math={s['q3_math_accurate']}" if qid == "Q3_paywall_math" else "")
            )

    wall_elapsed = round(time.perf_counter() - wall_t0, 3)
    ordered_results = [results_by_id[q["id"]] for q in selected]

    known_calls = [r["llm_calls"] for r in ordered_results if isinstance(r["llm_calls"], int)]
    payload = {
        "mode": "treatment",
        "engine": "v2_truth_ledger",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "model": cfg["model"],
        "base_url": cfg["base_url"],
        "thinking_mode": cfg["thinking_mode"],
        "wall_time_sec": wall_elapsed,
        "summary": {
            "total_questions": len(ordered_results),
            "succeeded": sum(1 for r in ordered_results if r["ok"]),
            "avg_latency_sec": round(
                sum(r["latency_sec"] for r in ordered_results) / max(1, len(ordered_results)), 3
            ),
            "total_llm_calls": sum(known_calls) if known_calls else None,
            "avg_llm_calls": round(sum(known_calls) / len(known_calls), 2) if known_calls else None,
            "total_tokens": sum(r["usage"]["total_tokens"] for r in ordered_results),
            "sanity_pass_counts": {
                "no_pending_verify": sum(1 for r in ordered_results if not r["sanity"]["has_pending_verify"]),
                "no_negative_win_rate": sum(1 for r in ordered_results if not r["sanity"]["has_negative_win_rate"]),
                "weights_sum_100": sum(1 for r in ordered_results if r["sanity"]["weights_sum_100"] is True),
                "has_standalone_article": sum(1 for r in ordered_results if r["sanity"]["has_standalone_article"] is True),
                "no_jargon_leak": sum(1 for r in ordered_results if not r["sanity"]["has_jargon_leak"]),
                "q3_math_accurate": next(
                    (r["sanity"]["q3_math_accurate"] for r in ordered_results if r["id"] == "Q3_paywall_math"),
                    None,
                ),
            },
        },
        "results": ordered_results,
    }

    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[Treatment] Saved results to {out_path} (wall={wall_elapsed:.2f}s)")
    return out_path


# ---------------------------------------------------------------------------
# Mode 3: Side-by-Side Markdown Comparison Report
# ---------------------------------------------------------------------------

def _badge(flag: Optional[bool], *, invert: bool = False) -> str:
    """Format boolean sanity flag into a clear PASS/FAIL/N/A badge.

    If invert=True, False means PASS (e.g., has_jargon_leak=False -> PASS).
    """
    if flag is None:
        return "N/A"
    good = (not flag) if invert else bool(flag)
    return "PASS" if good else "FAIL"


def _excerpt(text: str, limit: int = 900) -> str:
    clean = (text or "").strip()
    if len(clean) <= limit:
        return clean
    return clean[:limit].rstrip() + "\n\n... *(truncated for summary; see JSON for full output)*"


def _render_treatment_excerpt(item: Dict[str, Any]) -> List[str]:
    lines: List[str] = []
    if not item.get("ok"):
        lines.append(f"- **Status**: ERROR (`{item.get('error')}`)")
        return lines

    verdict = item.get("verdict") or {}
    zh = verdict.get("zh") if isinstance(verdict.get("zh"), dict) else verdict
    title = verdict.get("title") or zh.get("title") or ""
    stat = verdict.get("stat") or zh.get("stat") or ""
    insight = verdict.get("insight") or verdict.get("sub") or zh.get("insight") or ""
    shape = (
        (verdict.get("truth_ledger") or {}).get("verdict_type")
        or verdict.get("verdict_shape")
        or verdict.get("shape")
        or ((item.get("ledger") or {}).get("ledger") or {}).get("verdict_type")
        or (item.get("ledger") or {}).get("verdict_type")
        or "—"
    )

    lines.append(f"- **Headline**: `{stat}` — **{title}** (shape: `{shape}`)")
    if insight:
        lines.append(f"- **Insight**: {insight}")

    bars = verdict.get("bars") or zh.get("bars") or []
    if bars:
        lines.append("- **Comparison Bars**:")
        for b in bars[:5]:
            if isinstance(b, dict):
                lines.append(f"  - {b.get('label') or b.get('name')}: `{b.get('val') or b.get('value')}`")

    diag = item["sanity"]["diagnostics"]
    if diag.get("weights_list"):
        lines.append(f"- **Cohort Weights**: {diag['weights_list']} (sum = `{diag['weights_sum_value']}%`)")

    article = verdict.get("article") or zh.get("article") or {}
    if isinstance(article, dict) and article.get("title"):
        lines.append(f"- **Standalone Article**: 《{article.get('title')}》")
        if article.get("lead"):
            lines.append(f"  - *Lead*: {_excerpt(str(article['lead']), 280)}")
        secs = [
            (s.get("heading") or s.get("h"))
            for s in (article.get("sections") or [])
            if isinstance(s, dict) and (s.get("heading") or s.get("h"))
        ]
        if secs:
            lines.append(f"  - *Sections ({len(secs)})*: " + " / ".join(str(h) for h in secs[:6]))
        closing_txt = article.get("closing") or article.get("hook")
        if closing_txt:
            lines.append(f"  - *Closing / Hook*: {_excerpt(str(closing_txt), 220)}")

    r6 = verdict.get("report6") or zh.get("report6") or {}
    if isinstance(r6, dict) and r6.get("sec1_summary"):
        sec1 = r6["sec1_summary"]
        if isinstance(sec1, dict) and sec1.get("lead"):
            lines.append(f"- **Report Sec 1 Lead**: {_excerpt(str(sec1['lead']), 300)}")

    # Show any sanity failures explicitly
    failures: List[str] = []
    if diag.get("pending_hits"):
        failures.append(f"pending_verify={diag['pending_hits']}")
    if diag.get("negative_win_rate_hits"):
        failures.append(f"negative_win_rate={diag['negative_win_rate_hits']}")
    if diag.get("jargon_hits"):
        failures.append(f"jargon_leak={diag['jargon_hits']}")
    if failures:
        lines.append(f"- **Sanity Flags**: `{'; '.join(failures)}`")

    return lines


def run_report_mode(out_dir: Path) -> Path:
    control_path = out_dir / CONTROL_FILENAME
    treatment_path = out_dir / TREATMENT_FILENAME
    report_path = out_dir / REPORT_FILENAME

    control_data = json.loads(control_path.read_text(encoding="utf-8")) if control_path.exists() else None
    treatment_data = json.loads(treatment_path.read_text(encoding="utf-8")) if treatment_path.exists() else None

    if not control_data and not treatment_data:
        raise SystemExit(
            f"ERROR: Neither {control_path} nor {treatment_path} exists. "
            "Run --mode control and/or --mode treatment first."
        )

    ctrl_map = {r["id"]: r for r in (control_data or {}).get("results", [])}
    trt_map = {r["id"]: r for r in (treatment_data or {}).get("results", [])}

    lines: List[str] = [
        "# 5-Question Live A/B Benchmark Report: Direct DeepSeek vs Truth Ledger Engine",
        "",
        f"- **Generated (UTC)**: `{datetime.now(timezone.utc).isoformat()}`",
        f"- **Control Cache**: `{control_path.name}` ({'present' if control_data else 'MISSING'})",
        f"- **Treatment Cache**: `{treatment_path.name}` ({'present' if treatment_data else 'MISSING'})",
    ]
    if control_data:
        lines.append(
            f"- **Control Model**: `{control_data.get('model')}` "
            f"(thinking=`{control_data.get('thinking_mode')}`, wall=`{control_data.get('wall_time_sec')}s`)"
        )
    if treatment_data:
        lines.append(
            f"- **Treatment Model**: `{treatment_data.get('model')}` "
            f"(thinking=`{treatment_data.get('thinking_mode')}`, wall=`{treatment_data.get('wall_time_sec')}s`)"
        )

    # 1. Summary Metrics Table
    lines.extend(["", "## 1. Executive Summary Metrics", ""])
    lines.extend([
        "| Metric | Direct DeepSeek (Control) | Truth Ledger Engine (Treatment) |",
        "| :--- | :---: | :---: |",
    ])

    def _c_sum(key: str, default: Any = "—") -> Any:
        return (control_data or {}).get("summary", {}).get(key, default)

    def _t_sum(key: str, default: Any = "—") -> Any:
        return (treatment_data or {}).get("summary", {}).get(key, default)

    c_res = (control_data or {}).get("results", [])
    t_res = (treatment_data or {}).get("results", [])

    def _fmt_rate(items: List[Dict[str, Any]], fn: Callable[[Dict[str, Any]], Optional[bool]]) -> str:
        if not items:
            return "—"
        vals = [fn(r) for r in items if fn(r) is not None]
        if not vals:
            return "N/A"
        return f"{sum(1 for v in vals if v)}/{len(vals)}"

    lines.append(f"| Questions Succeeded | {_c_sum('succeeded')}/{_c_sum('total_questions')} | {_t_sum('succeeded')}/{_t_sum('total_questions')} |")
    lines.append(f"| Concurrent Wall Time | {control_data.get('wall_time_sec') if control_data else '—'}s | {treatment_data.get('wall_time_sec') if treatment_data else '—'}s |")
    lines.append(f"| Avg Per-Question Latency | {_c_sum('avg_latency_sec')}s | {_t_sum('avg_latency_sec')}s |")
    lines.append(f"| Total LLM Calls | {_c_sum('total_llm_calls')} | {_t_sum('total_llm_calls')} |")
    lines.append(f"| Total Tokens | {_c_sum('total_tokens')} | {_t_sum('total_tokens')} |")
    lines.append(
        f"| No `pending_verify` | "
        f"{_fmt_rate(c_res, lambda r: not r['sanity']['has_pending_verify'])} | "
        f"{_fmt_rate(t_res, lambda r: not r['sanity']['has_pending_verify'])} |"
    )
    lines.append(
        f"| No Negative Win Rate | "
        f"{_fmt_rate(c_res, lambda r: not r['sanity']['has_negative_win_rate'])} | "
        f"{_fmt_rate(t_res, lambda r: not r['sanity']['has_negative_win_rate'])} |"
    )
    lines.append(
        f"| Cohort Weights Sum = 100% | "
        f"{_fmt_rate(c_res, lambda r: r['sanity']['weights_sum_100'])} | "
        f"{_fmt_rate(t_res, lambda r: r['sanity']['weights_sum_100'])} |"
    )
    lines.append(
        f"| Standalone Editorial Article | "
        f"{_fmt_rate(c_res, lambda r: r['sanity']['has_standalone_article'])} | "
        f"{_fmt_rate(t_res, lambda r: r['sanity']['has_standalone_article'])} |"
    )
    lines.append(
        f"| Zero Jargon Leak | "
        f"{_fmt_rate(c_res, lambda r: not r['sanity']['has_jargon_leak'])} | "
        f"{_fmt_rate(t_res, lambda r: not r['sanity']['has_jargon_leak'])} |"
    )

    c_q3 = ctrl_map.get("Q3_paywall_math")
    t_q3 = trt_map.get("Q3_paywall_math")
    lines.append(
        f"| Q3 Exact Math (`$40,764.63 vs $26,100`) | "
        f"{_badge(c_q3['sanity']['q3_math_accurate']) if c_q3 else '—'} | "
        f"{_badge(t_q3['sanity']['q3_math_accurate']) if t_q3 else '—'} |"
    )

    # 2. Per-Question Scoreboard
    lines.extend(["", "## 2. Per-Question Scoreboard", ""])
    lines.extend([
        "| ID | Scope / Shape | Ctrl Lat | Trt Lat | Trt Calls | Pending | Neg WR | W=100% | Article | Jargon | Q3 Math |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ])
    for q in BENCHMARK_QUESTIONS:
        qid = q["id"]
        c = ctrl_map.get(qid)
        t = trt_map.get(qid)
        c_lat = f"{c['latency_sec']:.1f}s" if c else "—"
        t_lat = f"{t['latency_sec']:.1f}s" if t else "—"
        t_calls = str(t["llm_calls"]) if (t and t.get("llm_calls") is not None) else "—"
        s = (t or c or {}).get("sanity") or {}
        lines.append(
            f"| `{qid}` | `{q['scope']}/{q['expected_shape']}` | {c_lat} | {t_lat} | {t_calls} | "
            f"{_badge(s.get('has_pending_verify'), invert=True)} | "
            f"{_badge(s.get('has_negative_win_rate'), invert=True)} | "
            f"{_badge(s.get('weights_sum_100'))} | "
            f"{_badge(s.get('has_standalone_article'))} | "
            f"{_badge(s.get('has_jargon_leak'), invert=True)} | "
            f"{_badge(s.get('q3_math_accurate'))} |"
        )

    # 3. Q3 Verifiable Math Audit
    lines.extend([
        "",
        "## 3. Q3 Exact Math Audit (`Q3_paywall_math`)",
        "",
        "- **Formula**: Option A = `300 × $29 × (1 - 0.9^6) / (1 - 0.9)` = **`$40,764.63`** "
        "(integer-rounded subscribers per month: `1,406 × $29 = $40,774.00`); "
        "Option B = `150 × $29 × 6` = **`$26,100.00`**; "
        "Difference = **`+$14,664.63`** (integer-rounded: **`+$14,674.00`**) in favor of Option A.",
    ])
    for arm_name, item in (("Control (Direct DeepSeek)", c_q3), ("Treatment (Truth Ledger)", t_q3)):
        if not item:
            lines.append(f"- **{arm_name}**: *(not run yet)*")
            continue
        d = item["sanity"]["diagnostics"].get("q3_math_detail") or {}
        obs = d.get("observed") or {}
        hc = d.get("headline_consistent")
        hc_str = f", headline_consistent=`{_badge(hc)}`" if hc is not None else ""
        lines.append(
            f"- **{arm_name}**: **{_badge(d.get('accurate'))}** "
            f"(strict continuous: `{_badge(d.get('strict_continuous_accurate'))}`, "
            f"int-rounded: `{_badge(d.get('int_rounded_accurate'))}`{hc_str}) — "
            f"closest A=`{obs.get('closest_option_a')}` (err `{obs.get('abs_err_option_a')}`), "
            f"B=`{obs.get('closest_option_b')}` (err `{obs.get('abs_err_option_b')}`), "
            f"diff=`{obs.get('closest_diff')}` (err `{obs.get('abs_err_diff')}`)"
        )

    # 4. Per-Question Side-by-Side Excerpts
    lines.extend(["", "## 4. Per-Question Side-by-Side Excerpts", ""])
    for q in BENCHMARK_QUESTIONS:
        qid = q["id"]
        c = ctrl_map.get(qid)
        t = trt_map.get(qid)
        lines.extend([
            f"### {qid} — {q['label']}",
            "",
            f"> **Question** (`{q['scope']}` / `{q['expected_shape']}`): {q['question']}",
            f"> **Blueprint Params**: `{json.dumps(q['blueprint_params'], ensure_ascii=False)}`",
            "",
            "#### Control — Direct DeepSeek",
            "",
        ])
        if c:
            lines.append(
                f"- **Latency**: `{c['latency_sec']:.2f}s` | **Tokens**: `{c['usage']['total_tokens']}` | "
                f"**Length**: `{c['output_chars']} chars` | "
                f"**Jargon Leak**: `{c['sanity']['has_jargon_leak']}`"
            )
            lines.extend(["", "```markdown", _excerpt(c.get("output_text") or "", 1000), "```", ""])
        else:
            lines.extend(["*(Control run not available)*", ""])

        lines.extend(["#### Treatment — Truth Ledger Engine", ""])
        if t:
            lines.append(
                f"- **Latency**: `{t['latency_sec']:.2f}s` "
                f"(engine `{t['engine_latency_sec']:.2f}s` + adapter `{t['adapter_latency_sec']:.2f}s`) | "
                f"**LLM Calls**: `{t['llm_calls']}` | **Tokens**: `{t['usage']['total_tokens']}`"
            )
            lines.extend(_render_treatment_excerpt(t))
            lines.append("")
        else:
            lines.extend(["*(Treatment run not available yet — run `--mode treatment` after `v2_truth_ledger` lands)*", ""])

    report_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    print(f"[Report] Rendered side-by-side report to {report_path}")
    return report_path


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------

def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode",
        required=True,
        choices=("control", "treatment", "report"),
        help="Benchmark stage to run.",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_SCRATCH_DIR,
        help="Directory for cached JSON outputs and Markdown report.",
    )
    parser.add_argument(
        "--questions",
        nargs="+",
        choices=[q["id"] for q in BENCHMARK_QUESTIONS],
        help="Optional subset of question IDs to run.",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=5,
        help="Max concurrent threads (default: 5).",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=3000,
        help="Max completion tokens for --mode control (default: 3000).",
    )
    parser.add_argument(
        "--thinking",
        choices=("auto", "disabled", "enabled", "off"),
        default=None,
        help="Override LLM_THINKING mode (default: from .env / auto).",
    )
    parser.add_argument(
        "--force-stdlib-llm",
        action="store_true",
        help="In --mode treatment, inject the counted stdlib urllib LLM callable when llm_fn is supported.",
    )
    args = parser.parse_args(argv)

    if args.mode == "control":
        run_control_mode(
            args.out_dir,
            question_ids=args.questions,
            workers=args.workers,
            max_tokens=args.max_tokens,
            thinking=args.thinking,
        )
    elif args.mode == "treatment":
        run_treatment_mode(
            args.out_dir,
            question_ids=args.questions,
            workers=args.workers,
            thinking=args.thinking,
            force_stdlib_llm=args.force_stdlib_llm,
        )
    elif args.mode == "report":
        run_report_mode(args.out_dir)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
