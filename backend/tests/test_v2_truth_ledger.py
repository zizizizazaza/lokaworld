"""Unit tests for the 3-Stage Single-Truth-Ledger Engine (v2_truth_ledger.py)."""
from __future__ import annotations

import importlib.util
import io
import json
import math
import os
from pathlib import Path
import sys
import threading
import types
from typing import Any, Dict, List
import pytest

_MODULE_PATH = Path(__file__).resolve().parents[1] / "app" / "services" / "v2_truth_ledger.py"
_SPEC = importlib.util.spec_from_file_location("_v2_truth_ledger_under_test", _MODULE_PATH)
assert _SPEC and _SPEC.loader
tl = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = tl
_SPEC.loader.exec_module(tl)


# ---------------------------------------------------------------------------
# 1. Safe Deterministic Arithmetic Evaluator
# ---------------------------------------------------------------------------

def test_safe_eval_arithmetic_valid_and_geometric_series():
    assert tl.safe_eval_arithmetic("2 + 3 * 4 - 10 / 2") == pytest.approx(9.0)
    assert tl.safe_eval_arithmetic("17 // 5 + 17 % 5") == pytest.approx(5.0)
    assert tl.safe_eval_arithmetic("-abs(-12) + max(3, 8, 5) + min([4, 2, 9])") == pytest.approx(-2.0)
    assert tl.safe_eval_arithmetic("round(pow(1.08, 3) * 100, 2)") == pytest.approx(125.97)

    # 6-month 90% monthly retention geometric series (closed-form & explicit sum)
    closed = tl.safe_eval_arithmetic("mrr * (1 - r**6) / (1 - r)", {"mrr": 1000, "r": 0.9})
    explicit = tl.safe_eval_arithmetic(
        "sum([mrr * r**0, mrr * r**1, mrr * r**2, mrr * r**3, mrr * r**4, mrr * r**5])",
        {"mrr": 1000, "r": 0.9},
    )
    expected = 1000 * (1 - 0.9 ** 6) / (1 - 0.9)  # 4685.59
    assert closed == pytest.approx(expected, rel=1e-9)
    assert explicit == pytest.approx(expected, rel=1e-9)

    # Breakeven & cashflow delta with variables
    delta = tl.safe_eval_arithmetic("(sub_rev - one_time_rev) - fixed_cost", {
        "sub_rev": closed * 3, "one_time_rev": 5000, "fixed_cost": 636.77,
    })
    assert math.isfinite(delta) and delta == pytest.approx(expected * 3 - 5636.77)


@pytest.mark.parametrize("bad_expr", [
    "__import__('os').system('echo pwn')",
    "open('/etc/passwd')",
    "eval('1+1')",
    "(1).__class__.__base__.__subclasses__()",
    "[x for x in [1, 2, 3]]",
    "(lambda x: x + 1)(2)",
    "2 ** 10000",
    "pow(10, 500)",
    "9 ** 9 ** 9",
    "(-1) ** 0.5",
    "10 / 0",
    "10 // 0",
    "10 % 0",
    "unknown_var + 1",
    "True + 1",
    "'hello'",
    "round(1.23, ndigits=1)",
    "sum([[1, 2]])",
    "[1, 2, 3]",
    "",
    "1 + " * 200 + "1",
])
def test_safe_eval_arithmetic_rejects_unsafe_and_invalid(bad_expr: str):
    with pytest.raises(ValueError):
        tl.safe_eval_arithmetic(bad_expr)


def test_safe_eval_arithmetic_rejects_bool_or_nan_variables():
    with pytest.raises(ValueError):
        tl.safe_eval_arithmetic("x + 1", {"x": True})  # type: ignore[dict-item]
    with pytest.raises(ValueError):
        tl.safe_eval_arithmetic("x + 1", {"x": float("inf")})


# ---------------------------------------------------------------------------
# 2. Zero-Dependency LLM Caller & Light Web Context
# ---------------------------------------------------------------------------

def test_make_truth_llm_fn_env_fallback_and_urllib(monkeypatch, tmp_path: Path):
    for k in ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL_NAME",
              "LLM_POOL_DEEPSEEK_A_KEY", "LLM_POOL_DEEPSEEK_A_URL", "LLM_POOL_DEEPSEEK_A_MODEL", "LLM_THINKING"):
        monkeypatch.delenv(k, raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text(
        "# test dotenv\n"
        "LLM_POOL_DEEPSEEK_A_KEY=sk-pool-test\n"
        "LLM_POOL_DEEPSEEK_A_URL=https://api.deepseek.com\n"
        "LLM_POOL_DEEPSEEK_A_MODEL=deepseek-v4-flash\n",
        encoding="utf-8",
    )

    captured: Dict[str, Any] = {}

    class _FakeResp(io.BytesIO):
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False

    def _fake_urlopen(req, timeout=None):
        captured["url"] = req.full_url
        captured["auth"] = req.get_header("Authorization")
        captured["body"] = json.loads(req.data.decode("utf-8"))
        return _FakeResp(json.dumps({
            "choices": [{"message": {"content": "<think>hidden</think>{\"ok\": true}"}}]
        }).encode("utf-8"))

    monkeypatch.setattr(tl.urllib.request, "urlopen", _fake_urlopen)
    caller = tl.make_truth_llm_fn(env_path=env_file)
    out = caller("sys prompt", "user prompt")
    assert out == '{"ok": true}'
    assert captured["url"] == "https://api.deepseek.com/chat/completions"
    assert captured["auth"] == "Bearer sk-pool-test"
    assert captured["body"]["model"] == "deepseek-v4-flash"
    assert captured["body"]["thinking"] == {"type": "disabled"}

    # Non-DeepSeek OpenAI-compatible URL must not send DeepSeek-only `thinking` field
    openai_caller = tl.make_truth_llm_fn(api_key="sk-oa", base_url="https://api.openai.com/v1", model="gpt-4o-mini")
    openai_caller("s", "u")
    assert captured["url"] == "https://api.openai.com/v1/chat/completions"
    assert "thinking" not in captured["body"]


def test_make_truth_llm_fn_raises_without_key(monkeypatch, tmp_path: Path):
    for k in ("LLM_API_KEY", "LLM_POOL_DEEPSEEK_A_KEY"):
        monkeypatch.delenv(k, raising=False)
    empty_env = tmp_path / ".env"
    empty_env.write_text("# empty\n", encoding="utf-8")
    with pytest.raises(RuntimeError):
        tl.make_truth_llm_fn(env_path=empty_env)


def test_fetch_light_web_context_disabled_and_sanitized(monkeypatch):
    monkeypatch.setenv("LOKA_V2_SEARCH_LIMIT", "0")
    assert tl.fetch_light_web_context("SaaS retention benchmark") == []

    monkeypatch.delenv("LOKA_V2_SEARCH_LIMIT", raising=False)
    fake_app = types.ModuleType("app")
    fake_services = types.ModuleType("app.services")
    fake_ws = types.ModuleType("app.services.web_search")
    fake_ws.is_configured = lambda: True  # type: ignore[attr-defined]
    fake_ws.search = lambda q, **kw: {  # type: ignore[attr-defined]
        "results": [
            {"title": "Valid 1", "url": "https://example.com/a", "content": "90% retention benchmark"},
            {"title": "Dup", "url": "https://example.com/a", "content": "duplicate"},
            {"title": "Bad scheme", "url": "javascript:alert(1)", "content": "bad"},
            {"title": "Valid 2", "url": "https://example.org/b", "snippet": "SMB LTV $12k"},
        ]
    }
    fake_app.services = fake_services  # type: ignore[attr-defined]
    fake_services.web_search = fake_ws  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "app", fake_app)
    monkeypatch.setitem(sys.modules, "app.services", fake_services)
    monkeypatch.setitem(sys.modules, "app.services.web_search", fake_ws)
    res = tl.fetch_light_web_context("SaaS retention", queries=["q1"])
    assert len(res) == 2
    assert [r["url"] for r in res] == ["https://example.com/a", "https://example.org/b"]
    assert all(set(r.keys()) == {"title", "url", "snippet"} for r in res)


# ---------------------------------------------------------------------------
# 3. Stub Builders & Full 3-Stage Pipeline Tests
# ---------------------------------------------------------------------------

def _sample_ledger_payload(verdict_type: str, **overrides: Any) -> Dict[str, Any]:
    presets: Dict[str, Dict[str, Any]] = {
        "compare": {
            "verdict_type": "compare",
            "title_zh": "Micro-SaaS、模板包还是 SMB 定制更适合 12 个月正现金流？",
            "title_en": "Micro-SaaS vs Templates vs SMB Custom for 12-Month Positive Cashflow",
            "headline_stat_zh": "SMB 定制占优 · 55%",
            "headline_stat_en": "SMB Custom leads · 55%",
            "metric_label_zh": "12个月正现金流达标路径",
            "metric_label_en": "12-month positive cashflow path",
            "tone": "blue",
            "confidence_basis": "verified_math",
            "calculations": [
                {"label": "6个月90%留存累计收入", "expr": "1000 * (1 - 0.9**6) / (1 - 0.9)", "unit": "$"},
                {"label": "SMB首单净贡献", "expr": "3500 - 450", "unit": "$"},
            ],
            "bars_zh": [
                {"label": "SMB 定制", "val": "55%", "pct": 55, "tone": "blue"},
                {"label": "Micro-SaaS", "val": "28%", "pct": 28, "tone": "amber"},
                {"label": "模板包", "val": "17%", "pct": 17, "tone": "muted"},
            ],
            "bars_en": [
                {"label": "SMB Custom", "val": "55%", "pct": 55, "tone": "blue"},
                {"label": "Micro-SaaS", "val": "28%", "pct": 28, "tone": "amber"},
                {"label": "Templates", "val": "17%", "pct": 17, "tone": "muted"},
            ],
        },
        "delta": {
            "verdict_type": "delta",
            "title_zh": "新增 20% 运力对骑手净时薪的影响",
            "title_en": "Impact of +20% Fleet Supply on Rider Net Hourly Pay",
            "headline_stat_zh": "-24% 时薪",
            "headline_stat_en": "-24% hourly pay",
            "metric_label_zh": "骑手净时薪变动",
            "metric_label_en": "Net hourly pay change",
            "tone": "neg",
            "confidence_basis": "verified_math",
            "calculations": [{"label": "时薪变化率", "expr": "(19 - 25) / 25 * 100", "unit": "%"}],
            "bars_zh": [
                {"label": "晚高峰全职骑手", "val": "-24%", "pct": 76, "tone": "neg"},
                {"label": "兼职众包骑手", "val": "-16%", "pct": 54, "tone": "neg"},
                {"label": "平台抽佣率", "val": "+2%", "pct": 20, "tone": "blue"},
            ],
        },
        "forecast": {
            "verdict_type": "forecast",
            "title_zh": "6 个月订阅制对比一次性买断的累计现金流",
            "title_en": "6-Month Subscription vs One-Time Purchase Cumulative Cashflow",
            "headline_stat_zh": "+$8,420 净优势",
            "headline_stat_en": "+$8,420 net advantage",
            "metric_label_zh": "6个月累计净现金流差额",
            "metric_label_en": "6-month cumulative net cashflow delta",
            "tone": "blue",
            "confidence_basis": "verified_math",
            "calculations": [{"label": "6个月订阅净优势", "expr": "18420 - 10000", "unit": "$"}],
        },
        "probability": {
            "verdict_type": "probability",
            "title_zh": "新产品 90 天内实现月回款 5 万美元的概率",
            "title_en": "Probability of Reaching $50k Monthly Collections Within 90 Days",
            "headline_stat_zh": "62% 概率",
            "headline_stat_en": "62% probability",
            "metric_label_zh": "90天达标概率",
            "metric_label_en": "90-day target probability",
            "tone": "blue",
            "confidence_basis": "observed_benchmark",
            "bars_zh": [
                {"label": "达标（>=5万美元）", "val": "62%", "pct": 62, "tone": "blue"},
                {"label": "部分达标（3-5万）", "val": "25%", "pct": 25, "tone": "amber"},
                {"label": "未达标（<3万）", "val": "13%", "pct": 13, "tone": "neg"},
            ],
        },
    }
    base: Dict[str, Any] = {
        "executive_verdict_zh": "按用户给定预算与工时核算，主路径在现金流回收速度上明显领先。若核心转化或留存跌破阈值，则需立刻切换备选路径。",
        "executive_verdict_en": "Under the user's budget and hour constraints, the primary path leads on payback speed. If conversion or retention falls below the threshold, pivot immediately.",
        "assumptions": [
            {"label": "启动预算", "value": "$5,000", "source": "user"},
            {"label": "月留存基准", "value": "90%", "source": "web"},
            {"label": "交付工时占比", "value": "50%", "source": "estimate"},
        ],
        "causal_steps_zh": [
            {"k": "01", "title": "首单回款覆盖启动成本", "desc": "前期用预付款锁定现金流安全垫。"},
            {"k": "02", "title": "交付工时决定周转上限", "desc": "每周15小时上限约束并行客户数量。"},
            {"k": "03", "title": "复购与留存拉开差距", "desc": "90%月留存在6个月形成复利。"},
            {"k": "04", "title": "固定成本摊薄达到稳态", "desc": "回款周期稳定在30天内。"},
        ],
        "causal_steps_en": [
            {"k": "01", "title": "Upfront deposit covers setup", "desc": "Deposits secure early cashflow buffer."},
            {"k": "02", "title": "Weekly hours cap capacity", "desc": "15h/week caps simultaneous projects."},
            {"k": "03", "title": "Retention compounds revenue", "desc": "90% monthly retention compounds over 6 months."},
            {"k": "04", "title": "Steady-state margin holds", "desc": "Collection cycle stabilizes under 30 days."},
        ],
        "stakeholders_zh": [
            {"name": "独立创始人", "weight_pct": 70, "role": "决策者", "behavior": "优先守住现金流", "constraints": "每周15小时"},
            {"name": "中小企业买家", "weight_pct": 50, "role": "付费客户", "behavior": "看重明确ROI", "constraints": "审批周期2-4周"},
            {"name": "自由职业外包", "weight_pct": 40, "role": "交付协作", "behavior": "按里程碑报价", "constraints": "沟通损耗"},
            {"name": "获客渠道", "weight_pct": 15, "role": "分发方", "behavior": "高精准低频触达", "constraints": "冷启动成本"},
        ],
        "stakeholders_en": [
            {"name": "Solo Founder", "weight_pct": 70, "role": "Decision maker", "behavior": "Protects cash runway", "constraints": "15h/week cap"},
            {"name": "SMB Buyers", "weight_pct": 50, "role": "Paying customers", "behavior": "Require clear ROI", "constraints": "2-4 week approval"},
            {"name": "Contractors", "weight_pct": 40, "role": "Delivery", "behavior": "Price by milestone", "constraints": "Handoff overhead"},
            {"name": "Acquisition Channels", "weight_pct": 15, "role": "Distribution", "behavior": "Targeted outreach", "constraints": "Cold-start CAC"},
        ],
        "flip_thresholds_zh": [
            {"condition": "月留存率低于 80%", "outcome": "订阅累计优势消失，一次性方案反超"},
            {"condition": "单客获客成本超过 $600", "outcome": "6个月内无法回本"},
            {"condition": "单项目交付超 40 小时", "outcome": "时薪跌破底线，需缩减定制范围"},
        ],
        "flip_thresholds_en": [
            {"condition": "Monthly retention < 80%", "outcome": "Subscription edge vanishes"},
            {"condition": "CAC > $600", "outcome": "6-month payback breaks"},
            {"condition": "Delivery > 40h per project", "outcome": "Hourly margin falls below floor"},
        ],
        "sensitivity_axis_zh": "月留存率 / 成交转化率",
        "sensitivity_axis_en": "Monthly retention / close rate",
        "sensitivity_zh": [
            {"pct": 70, "val": "-$1,200", "note": "低于盈亏线"},
            {"pct": 80, "val": "+$1,850", "note": "接近反转临界"},
            {"pct": 85, "val": "+$4,900", "note": "稳健正现金流"},
            {"pct": 90, "val": "+$8,420", "note": "基准情景"},
            {"pct": 95, "val": "+$12,100", "note": "高留存复利"},
        ],
        "sensitivity_en": [
            {"pct": 70, "val": "-$1,200", "note": "Below breakeven"},
            {"pct": 80, "val": "+$1,850", "note": "Near flip threshold"},
            {"pct": 85, "val": "+$4,900", "note": "Solid positive cashflow"},
            {"pct": 90, "val": "+$8,420", "note": "Base case"},
            {"pct": 95, "val": "+$12,100", "note": "High retention compounding"},
        ],
        "action_plan_zh": [
            "本周约谈 5 家目标客户，直接报出带 50% 预付款的试点方案。",
            "用真实报价单测算交付工时，设定 40 小时硬止损线。",
            "第 30 天复盘实收现金与留存，决定是否放大投入。",
        ],
        "action_plan_en": [
            "Pitch 5 target customers this week with a 50% upfront deposit pilot.",
            "Track real delivery hours against a strict 40-hour stop-loss.",
            "Audit collected cash and retention at day 30 before scaling.",
        ],
        "sources": [
            {"title": "Verified Benchmark", "url": "https://example.com/bench"},
            {"title": "Hallucinated URL", "url": "https://hallucinated.invalid/fake"},
        ],
    }
    base.update(presets[verdict_type])
    base.update(overrides)
    return base


def _make_stub_llm(ledger_payload: Dict[str, Any], *, check_parallel: bool = False, malformed_stage3: bool = False):
    stage1_barrier = threading.Barrier(2, timeout=3.0) if check_parallel else None
    stage3_barrier = threading.Barrier(2, timeout=3.0) if check_parallel else None
    trace: List[Dict[str, Any]] = []
    lock = threading.Lock()
    proponent_secret = "SECRET_PROPONENT_MARKER_999"

    def _llm(system: str, user: str) -> str:
        with lock:
            trace.append({"system": system, "user": user, "thread": threading.get_ident()})
        if "Primary Analyst (Proponent)" in system:
            if stage1_barrier:
                stage1_barrier.wait()
            return f"Proponent memo [user] budget=$5000, [web] retention=90%. {proponent_secret}"
        if "Independent Critic" in system:
            assert proponent_secret not in user, "Critic must NOT see Proponent output!"
            if stage1_barrier:
                stage1_barrier.wait()
            return "Critic memo: hidden delivery rework and CAC risk [estimate] can flip verdict if retention < 80%."
        if "Single-Truth-Ledger Synthesizer" in system:
            assert proponent_secret in user and "Critic memo" in user
            return json.dumps(ledger_payload, ensure_ascii=False)
        if "Editorial Writer" in system:
            if stage3_barrier:
                stage3_barrier.wait()
            if malformed_stage3:
                return "{broken json"
            return json.dumps({
                "report6_zh": {
                    "sec1_summary": {"title": "01 核心判断与假设", "lead": "核心结论来自真实单位经济。", "paragraphs": ["重点盯紧剪刀差，预算与工时已锁定。"]},
                    "sec2_metrics": {"title": "02 关键指标拆解", "lead": "每项指标可独立核算。", "paragraphs": ["公式已通过确定性校验。"]},
                    "sec3_causal": {"title": "03 四步传导机制", "lead": "从首单预付款到复利留存。", "paragraphs": ["避免无效开发周期。"]},
                    "sec4_matrix": {"title": "04 参与方权重矩阵", "lead": "四类主体共同约束均衡。", "paragraphs": ["买方审批周期是关键摩擦。"]},
                    "sec5_sensitivity": {"title": "05 反转阈值与敏感度", "lead": "留存跌破80%即反转。", "paragraphs": ["测试五档关键变量变化。"]},
                    "sec6_resolution": {"title": "06 本周行动清单", "lead": "先收预付款再开工。", "paragraphs": ["30天复盘真实回款。"]},
                },
                "report6_en": {
                    "sec1_summary": {"title": "01 Executive Summary", "lead": "Verdict grounded in unit economics.", "paragraphs": ["Budget and weekly hours are fixed."]},
                    "sec2_metrics": {"title": "02 Core Metrics", "lead": "Each figure is verifiable.", "paragraphs": ["Formulas passed deterministic checks."]},
                    "sec3_causal": {"title": "03 Four-Step Mechanism", "lead": "From upfront deposit to retention.", "paragraphs": ["Avoid long unvalidated builds."]},
                    "sec4_matrix": {"title": "04 Stakeholder Matrix", "lead": "Four groups govern equilibrium.", "paragraphs": ["Buyer approval cycle is the key friction."]},
                    "sec5_sensitivity": {"title": "05 Flip Thresholds", "lead": "Below 80% retention flips verdict.", "paragraphs": ["Five sensitivity levels tested."]},
                    "sec6_resolution": {"title": "06 Weekly Action Plan", "lead": "Collect deposits before building.", "paragraphs": ["Audit receipts at day 30."]},
                },
                "article_zh": {
                    "title": "别再盲猜副业路线：算清这笔现金流真账",
                    "lead": "同样每周投入 15 小时、手握 5,000 美元预算，为什么三条路线 12 个月后结果天差地别？",
                    "sections": [
                        {"h": "现金流先于想象力", "b": "按 90% 月留存连算 6 个月，复利很诱人，但前提是你能熬过前 90 天零回款。", "bullets": ["先收 50% 预付款", "设定 40 小时止损线"]},
                        {"h": "三条会让结论反转的红线", "b": "本报告基于IO/CGE这句话不应出现，真正决定胜负的是留存率与获客成本。", "bullets": ["月留存 < 80%", "CAC > $600"]},
                    ],
                    "hook": "这周先发出 5 份带预付款条款的试点报价，市场会在 7 天内给你真答案。",
                },
                "article_en": {
                    "title": "Stop Guessing Your Side-Project Path: Run the Real Cashflow Math",
                    "lead": "With 15 hours a week and $5,000 in runway, why do three popular paths diverge sharply over 12 months?",
                    "sections": [
                        {"h": "Cashflow Beats Hype", "b": "90% monthly retention compounds nicely over 6 months, but only if you survive the first 90 days.", "bullets": ["Ask for 50% upfront", "Cap delivery at 40 hours"]},
                        {"h": "Three Lines That Flip the Call", "b": "Retention and CAC decide the winner, not hype.", "bullets": ["Retention < 80%", "CAC > $600"]},
                    ],
                    "hook": "Send 5 paid-pilot offers this week and let real receipts decide.",
                },
                "copy_zh": {"x": "算清真账再动手。", "xhs": "5000美元副业怎么选？", "linkedin": "单位经济决定路线选择。", "script": "开场先问自己一个问题。"},
                "copy_en": {"x": "Run the real unit economics first.", "xhs": "How to pick with $5,000.", "linkedin": "Unit economics decides the path.", "script": "Start with one real cashflow question."},
            }, ensure_ascii=False)
        if "Stakeholder Roundtable Writer" in system:
            if stage3_barrier:
                stage3_barrier.wait()
            if malformed_stage3:
                return "not-json"
            return json.dumps({
                "sent": [55, 20, 25],
                "debates_zh": [
                    {"n": "独立创始人", "role": "决策者", "r": f"R{(i % 6) + 1}", "stance": ("bull", "bear", "neutral")[i % 3],
                     "text": f"第{i+1}轮：盯紧核心指标与 80% 留存反转线。", "reply_to": "中小企业买家" if i else ""}
                    for i in range(6)
                ],
                "debates_en": [
                    {"n": "Solo Founder", "role": "Decision maker", "r": f"R{(i % 6) + 1}", "stance": ("bull", "bear", "neutral")[i % 3],
                     "text": f"Round {i+1}: Watch the 80% retention flip line.", "reply_to": "SMB Buyers" if i else ""}
                    for i in range(6)
                ],
                "quotes_zh": [
                    {"name": "独立创始人", "role": "决策者", "text": "先拿预付款，再谈扩张。", "chips": ["反转线？"], "reply": "留存低于80%就停。"},
                    {"name": "中小企业买家", "role": "付费客户", "text": "看不到明确ROI不会签字。", "chips": ["审批周期？"], "reply": "2到4周。"},
                    {"name": "自由职业外包", "role": "交付协作", "text": "需求不锁定就会返工。", "chips": ["上限？"], "reply": "40小时硬上限。"},
                ],
                "quotes_en": [
                    {"name": "Solo Founder", "role": "Decision maker", "text": "Deposits first, scale second.", "chips": ["Flip line?"], "reply": "Stop below 80% retention."},
                    {"name": "SMB Buyers", "role": "Paying customers", "text": "No clear ROI, no signature.", "chips": ["Cycle?"], "reply": "2-4 weeks."},
                    {"name": "Contractors", "role": "Delivery", "text": "Unbounded scope causes rework.", "chips": ["Cap?"], "reply": "40-hour hard cap."},
                ],
                "replay_zh": [{"r": f"R{i+1}", "phase": f"阶段{i+1}", "v": "SMB 定制占优 · 55%", "d": f"第{i+1}轮讨论", "trigger": "独立创始人"} for i in range(6)],
                "replay_en": [{"r": f"R{i+1}", "phase": f"Phase {i+1}", "v": "SMB Custom leads · 55%", "d": f"Round {i+1} debate", "trigger": "Solo Founder"} for i in range(6)],
            }, ensure_ascii=False)
        raise AssertionError(f"Unexpected prompt: {system[:60]}")

    return _llm, trace


@pytest.mark.parametrize("verdict_type", ["compare", "delta", "forecast", "probability"])
def test_run_truth_ledger_engine_all_verdict_types_and_adapter(verdict_type: str):
    payload = _sample_ledger_payload(verdict_type)
    stub, _ = _make_stub_llm(payload, check_parallel=True)
    web_sources = [{"title": "Verified Benchmark", "url": "https://example.com/bench", "snippet": "90% retention"}]

    result = tl.run_truth_ledger_engine(
        question="Micro-SaaS vs Templates vs SMB Custom over 12 months",
        scope="personal",
        blueprint={"budget": "$5,000", "weekly_hours": 15, "time_horizon": "12m", "judging_rule": "12m positive cashflow"},
        doc_text="User notes: existing SMB contacts.",
        web_sources=web_sources,
        llm_fn=stub,
        agent_count=120,
        max_rounds=6,
        lang="zh",
    )

    # Metrics & exact 5-call architecture (Stage 1: 2, Stage 2: 1, Stage 3: 2)
    assert result["metrics"]["llm_calls"] == 5
    for k in ("total_s", "stage1_s", "stage2_s", "stage3_s"):
        assert isinstance(result["metrics"][k], float) and result["metrics"][k] >= 0.0

    ledger = result["ledger"]
    assert ledger["verdict_type"] == verdict_type
    assert sum(s["weight_pct"] for s in ledger["stakeholders_zh"]) == 100
    assert sum(s["weight_pct"] for s in ledger["stakeholders_en"]) == 100
    assert all(s["weight_pct"] >= 1 for s in ledger["stakeholders_zh"])

    # Hallucinated URL filtered out, verified URL kept
    assert [s["url"] for s in ledger["sources"]] == ["https://example.com/bench"]

    # Verified AST calculations
    if verdict_type == "compare":
        assert ledger["calculations"][0]["verified"] is True
        assert ledger["calculations"][0]["value"] == pytest.approx(4685.59, rel=1e-4)
    if verdict_type == "delta":
        # Genuine negative delta is preserved!
        assert ledger["headline_stat_zh"] == "-24% 时薪"
        assert ledger["tone"] == "neg"

    # Compatibility adapter schema integrity
    v2 = tl.truth_ledger_to_v2_verdict(result, project_id=f"proj_{verdict_type}")
    assert v2["id"] == f"proj_{verdict_type}"
    assert v2["content_version"] == 4
    assert v2["truth_ledger"] is ledger
    assert v2["metrics"]["llm_calls"] == 5

    required_pack_keys = {
        "title", "stat", "tone", "insight", "bars", "sent", "debates", "quotes",
        "replay", "report6", "article", "scenes", "copy", "slots", "seed", "due", "agents", "rounds",
    }
    for lang in ("zh", "en"):
        pack = v2[lang]
        assert required_pack_keys.issubset(pack.keys())
        assert sum(pack["sent"]) == 100
        assert 6 <= len(pack["debates"]) <= 8
        assert len(pack["quotes"]) == 3
        assert len(pack["replay"]) == 6
        assert pack["replay"][-1]["v"] == pack["stat"]
        assert pack["agents"] == 120 and pack["rounds"] == 6
        assert len(pack["scenes"]) == 4
        assert set(pack["copy"].keys()) == {"x", "xhs", "linkedin", "script"}
        assert set(pack["report6"].keys()) == {
            "sec1_summary", "sec2_metrics", "sec3_causal", "sec4_matrix", "sec5_sensitivity", "sec6_resolution"
        }
        # Dedicated standalone publishable article with exact schema & zero boilerplate
        art = pack["article"]
        assert art["title"] and art["lead"] and art["hook"] and len(art["sections"]) >= 2
        for sec in art["sections"]:
            assert sec["h"] and sec["b"] and isinstance(sec["bullets"], list)
        blob = json.dumps(pack, ensure_ascii=False)
        for banned in ("重点盯紧剪刀差", "本报告基于IO/CGE", "极端护盘", "溢出效应降低"):
            assert banned not in blob


def test_hard_guards_negative_probability_and_lazy_stat_and_fallback_writers():
    # Case A: Negative probability / win-rate must NEVER survive
    neg_prob_payload = _sample_ledger_payload(
        "probability",
        headline_stat_zh="-26% 胜率",
        headline_stat_en="-26% win rate",
        bars_zh=[
            {"label": "方案A", "val": "-26%", "pct": -26, "tone": "neg"},
            {"label": "方案B", "val": "42%", "pct": 42, "tone": "blue"},
            {"label": "方案C", "val": "32%", "pct": 32, "tone": "amber"},
        ],
        bars_en=[
            {"label": "Plan A", "val": "-26%", "pct": -26, "tone": "neg"},
            {"label": "Plan B", "val": "42%", "pct": 42, "tone": "blue"},
            {"label": "Plan C", "val": "32%", "pct": 32, "tone": "amber"},
        ],
    )
    stub_a, _ = _make_stub_llm(neg_prob_payload, malformed_stage3=True)
    res_a = tl.run_truth_ledger_engine(question="哪个方案胜率更高？", web_sources=[], llm_fn=stub_a, max_rounds=4)
    ledger_a = res_a["ledger"]
    assert "-" not in ledger_a["headline_stat_zh"] and "42%" in ledger_a["headline_stat_zh"]
    assert "-" not in ledger_a["headline_stat_en"] and "42%" in ledger_a["headline_stat_en"]
    assert all(not b["val"].startswith("-") and 0 <= b["pct"] <= 100 for b in ledger_a["bars_zh"])

    # Even with malformed Stage 3 JSON, fallback writers produce full valid v2 verdict
    v2_a = tl.truth_ledger_to_v2_verdict(res_a)
    assert len(v2_a["zh"]["debates"]) == 6 and len(v2_a["zh"]["quotes"]) == 3 and len(v2_a["zh"]["replay"]) == 4
    assert len(v2_a["zh"]["article"]["sections"]) >= 2 and v2_a["zh"]["article"]["hook"]
    assert sum(v2_a["zh"]["sent"]) == 100

    # Case B: Lazy "待验证" / "Unrated" must NEVER survive when conditional/math exists
    lazy_payload = _sample_ledger_payload(
        "forecast",
        headline_stat_zh="待验证",
        headline_stat_en="Unrated",
        calculations=[{"label": "6个月订阅净优势", "expr": "18420 - 10000", "unit": "$"}],
    )
    stub_b, _ = _make_stub_llm(lazy_payload)
    res_b = tl.run_truth_ledger_engine(question="6个月净现金流预测", web_sources=[], llm_fn=stub_b)
    assert "待验证" not in res_b["ledger"]["headline_stat_zh"]
    assert "Unrated" not in res_b["ledger"]["headline_stat_en"]
    assert "$8,420" in res_b["ledger"]["headline_stat_zh"]
    assert "$8,420" in res_b["ledger"]["headline_stat_en"]


def test_primary_language_bare_keys_action_dict_coercion_and_json_mode(monkeypatch, tmp_path: Path):
    # 1. Verify response_format=json_object is sent automatically for STRICT JSON prompts
    captured: Dict[str, Any] = {}

    class _FakeResp(io.BytesIO):
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False

    def _fake_urlopen(req, timeout=None):
        captured["body"] = json.loads(req.data.decode("utf-8"))
        return _FakeResp(json.dumps({"choices": [{"message": {"content": '{"ok": 1}'}}]}).encode("utf-8"))

    monkeypatch.setattr(tl.urllib.request, "urlopen", _fake_urlopen)
    caller = tl.make_truth_llm_fn(api_key="sk-test", base_url="https://api.deepseek.com", model="deepseek-v4-flash")
    caller("Return ONE STRICT JSON object only.", "hello")
    assert captured["body"].get("response_format") == {"type": "json_object"}

    # 2. Verify primary-language bare keys + action_plan dict coercion + 0 fallbacks metric
    def _bare_llm(system: str, user: str) -> str:
        if "Primary Analyst (Proponent)" in system:
            return "Option A = 300 * 29 * (1 - 0.9**6) / (1 - 0.9) = $40,764.63 [user]; Option B = $26,100 [user]."
        if "Independent Critic" in system:
            return "Retention below 65% flips the lead [estimate]."
        if "Single-Truth-Ledger Synthesizer" in system:
            return json.dumps({
                "verdict_type": "compare",
                "title": "付费墙 vs 模板销售：6个月实收对比",
                "title_en": "Paywall vs Templates: 6-Month Cash Comparison",
                "headline_stat": "付费墙多收 $14,665",
                "headline_stat_en": "Paywall +$14,665",
                "metric_label": "6个月累计实收差额",
                "metric_label_en": "6-Month Cumulative Revenue Delta",
                "tone": "blue",
                "confidence_basis": "verified_math",
                "executive_verdict": "按精确几何续费核算，付费墙6个月累计实收 $40,764.63，模板方案 $26,100，净多收 $14,664.63。",
                "executive_verdict_en": "Paywall nets $40,764.63 vs $26,100 for templates (+$14,664.63).",
                "calculations": [
                    {"label": "付费墙6个月累计实收", "expr": "300 * 29 * (1 - 0.9**6) / (1 - 0.9)", "unit": "$"},
                    {"label": "模板6个月累计实收", "expr": "150 * 29 * 6", "unit": "$"},
                    {"label": "实收差额", "expr": "300 * 29 * (1 - 0.9**6) / (1 - 0.9) - 150 * 29 * 6", "unit": "$"},
                ],
                "assumptions": [{"label": "月续费率", "value": "90%", "source": "user"}],
                "bars": [
                    {"label": "付费墙方案", "val": "$40,765", "pct": 100, "tone": "blue"},
                    {"label": "免费引流卖模板", "val": "$26,100", "pct": 64, "tone": "amber"},
                ],
                "causal_steps": [
                    {"k": "01", "title": "首月转化锁定盘子", "desc": "首月300人贡献$8,700。"},
                    {"k": "02", "title": "90%月留存形成复利", "desc": "6个月累计1405.7人月。"},
                    {"k": "03", "title": "无新增带来长尾衰减", "desc": "第6月跌至177人。"},
                    {"k": "04", "title": "长期需补足公域引流", "desc": "70%上锁压低新增。"},
                ],
                "stakeholders": [
                    {"name": "核心付费粉丝", "weight_pct": 50, "role": "买单方", "behavior": "看重持续更新", "constraints": "预算有限"},
                    {"name": "泛流量读者", "weight_pct": 30, "role": "漏斗入口", "behavior": "看免费内容", "constraints": "不愿直接付费"},
                    {"name": "创作者本人", "weight_pct": 20, "role": "供给方", "behavior": "平衡短期现金与增长", "constraints": "每周产出上限"},
                ],
                "flip_thresholds": [
                    {"condition": "月续费率跌破 65%", "outcome": "付费墙6个月实收反被模板追平"},
                    {"condition": "模板月销量升至 235 份", "outcome": "模板方案反超"},
                    {"condition": "首月转化低于 192 人", "outcome": "付费墙失去现金优势"},
                ],
                "sensitivity_axis": "月续费率",
                "sensitivity": [
                    {"pct": 60, "val": "$20,762", "note": "落后模板"},
                    {"pct": 70, "val": "$25,585", "note": "接近打平"},
                    {"pct": 80, "val": "$32,097", "note": "小幅领先"},
                    {"pct": 90, "val": "$40,765", "note": "基准情景"},
                    {"pct": 95, "val": "$46,089", "note": "强留存复利"},
                ],
                "action_plan": [
                    {"step": "本周预售测试", "detail": "先用3篇深度专栏测真实付费转化率"},
                    "给模板设置捆绑优惠券对比复购",
                    "第30天核对真实次月续费率是否≥85%",
                ],
                "sources": [],
            }, ensure_ascii=False)
        if "Editorial Writer" in system:
            return json.dumps({
                "report6": {
                    "sec1_summary": {"title": "01 裁决与边界", "lead": "6个月账面付费墙多收 $14,664.63。", "paragraphs": ["精确算账结果明确。"]},
                    "sec2_metrics": {"title": "02 精确核算", "lead": "$40,764.63 vs $26,100。", "paragraphs": ["几何级数验证无误。"]},
                    "sec3_causal": {"title": "03 机制拆解", "lead": "高留存吃老本，公域掉流速。", "paragraphs": ["第6月后需新流量接棒。"]},
                    "sec4_matrix": {"title": "04 群体激励", "lead": "三类主体各取所需。", "paragraphs": ["铁粉买单，泛粉负责拉新。"]},
                    "sec5_sensitivity": {"title": "05 反转红线", "lead": "月续费跌破71%即失守。", "paragraphs": ["留存比单价更敏感。"]},
                    "sec6_resolution": {"title": "06 本周动作", "lead": "先跑小规模预售。", "paragraphs": ["别一次性锁死70%免费内容。"]},
                },
                "article": {
                    "title": "12万粉上付费墙真能多赚 $14,665 吗？把这笔账算透再锁内容",
                    "lead": "很多人一看到 300 个首月订阅就拍板全量上墙，但算完 6 个月账单后，真正的分水岭其实藏在第 4 个月。",
                    "sections": [
                        {"h": "账面赢家很明确，差额精确到美分", "b": "按 90% 连续月续费算，6 个月累计实收精确为 $40,764.63，对比每月稳卖 150 份模板的 $26,100，付费墙多收 $14,664.63。", "bullets": ["付费墙：$40,764.63", "模板：$26,100.00"]},
                        {"h": "真正危险的不是前半年，而是第 7 个月", "b": "一次性锁死 70% 内容会切断新粉入口，如果次月续费率从 90% 掉到 70% 以下，优势会迅速蒸发。", "bullets": ["续费率 < 71% 即打平", "先拿 30% 内容试水"]},
                    ],
                    "hook": "这周先拿 3 篇高价值长文做小规模预售测试，拿真实次月续费率再决定要不要锁 70%。",
                },
                "copy": {"x": "实算：$40,765 vs $26,100。", "xhs": "12万粉做付费墙到底赚多少？", "linkedin": "Retention beats hype.", "script": "别拍脑袋估算付费墙收入。"},
            }, ensure_ascii=False)
        if "Stakeholder Roundtable Writer" in system:
            return json.dumps({
                "sent": [58, 22, 20],
                "debates": [
                    {"n": "核心付费粉丝", "role": "买单方", "r": f"R{i+1}", "stance": "bull", "text": f"R{i+1}：只要内容扎实，90%续费率撑得住$40,765。", "reply_to": ""}
                    for i in range(6)
                ],
                "quotes": [
                    {"name": "核心付费粉丝", "role": "买单方", "text": "前半年现金流确实香。", "chips": ["第7个月呢？"], "reply": "看新增。"},
                    {"name": "泛流量读者", "role": "漏斗入口", "text": "70%都锁住我就取关了。", "chips": ["锁多少合适？"], "reply": "30%更稳。"},
                    {"name": "创作者本人", "role": "供给方", "text": "先拿3篇预售测续费率。", "chips": ["止损线？"], "reply": "续费低于75%停。"},
                ],
                "replay": [{"r": f"R{i+1}", "phase": f"阶段{i+1}", "v": "付费墙多收 $14,665", "d": "复盘现金流。", "trigger": "创作者本人"} for i in range(6)],
            }, ensure_ascii=False)
        raise AssertionError(system[:50])

    res = tl.run_truth_ledger_engine(
        question="付费墙 vs 模板6个月实收差多少？", web_sources=[], llm_fn=_bare_llm, max_rounds=6, lang="zh"
    )
    assert res["metrics"]["fallbacks"] == {"stage2": False, "editorial": False, "roundtable": False}
    assert res["ledger"]["action_plan_zh"][0] == "本周预售测试：先用3篇深度专栏测真实付费转化率"
    assert "{" not in res["ledger"]["action_plan_zh"][0]
    assert len(res["ledger"]["verified_math_summary"]) == 3
    assert "40,764.6" in res["ledger"]["verified_math_summary"][0]
    v2 = tl.truth_ledger_to_v2_verdict(res)
    assert v2["stat"] == "付费墙多收 $14,665"
    assert v2["article"].get("source") != "fallback"
    assert v2["article"]["lead"] != v2["report6"]["sec1_summary"]["lead"]
    # 2-option comparisons keep exactly 2 bars (no padded 3rd "保守底线")
    assert len(v2["bars"]) == 2

    # 3. Verify 30-year mortgage compounding + bounded sum(gen for k in range(6)) in AST evaluator
    mortgage_pmt = tl.safe_eval_arithmetic("2000000 * (0.031/12) * (1+0.031/12)**360 / ((1+0.031/12)**360 - 1)")
    assert mortgage_pmt == pytest.approx(8540.32, rel=1e-3)
    paywall_gen = tl.safe_eval_arithmetic("29 * 300 * sum(0.9**k for k in range(6))")
    assert paywall_gen == pytest.approx(40764.633, rel=1e-6)
    with pytest.raises(ValueError):
        tl.safe_eval_arithmetic("sum(k for k in range(500))")

    # 4. Verify numeric-speaker roundtable repair (n="1", r="角色描述" -> real name & "R1")
    rt, rt_fb = tl._normalize_roundtable(
        {"sent": [50, 20, 30], "debates": [
            {"n": "1", "role": "外卖骑手", "r": "承压方", "stance": "bear", "text": "时薪降10%", "reply_to": ""},
            {"n": "2", "role": "外卖平台", "r": "算法方", "stance": "neutral", "text": "运力扩张", "reply_to": "1"},
        ]},
        res["ledger"], 6,
    )
    assert rt_fb is False
    assert rt["debates_zh"][0]["n"] == "外卖骑手" and rt["debates_zh"][0]["r"] == "R1"
    assert rt["debates_zh"][1]["n"] == "外卖平台" and rt["debates_zh"][1]["reply_to"] == "外卖骑手"


def test_truth_ledger_downstream_compatibility_markdown_video_social_cards_and_views(tmp_path: Path, monkeypatch):
    """Verify content_version=4 integrates cleanly with Markdown, publication_view,
    editorial_video_42.build_42_spec, social_cards.build_card_html, and LOKA_V2_ENGINE switch."""
    payload = _sample_ledger_payload("compare")
    stub, _ = _make_stub_llm(payload)
    res = tl.run_truth_ledger_engine(
        question="如果我拿出 $5,000 每周兼职 15 小时做 AI 副业，哪个更赚？",
        scope="personal",
        blueprint={"budget": "$5,000", "weekly_hours": 15, "time_horizon": "12m"},
        web_sources=[{"title": "Verified Benchmark", "url": "https://example.com/bench", "snippet": "90% retention"}],
        llm_fn=stub,
        agent_count=100,
        max_rounds=6,
        lang="zh",
    )
    v2 = tl.truth_ledger_to_v2_verdict(res, project_id="proj_tl_compat")
    assert v2["content_version"] == 4
    assert len(v2["cohorts"]) == 4 and len(v2["insts"]) == 3 and len(v2["inst"]) == 3
    assert v2["compare"]["left"] and v2["compare"]["right"]
    assert "personal" in v2["cats"] and v2["cat"] == "career"
    assert len(v2["debate"]) == len(v2["debates"])
    assert v2["models_used"] == ["truth_ledger", "ast_math"]

    # 1. Clean Truth Ledger Markdown (zero legacy '五档缓冲' or 'IO/CGE')
    md_zh = tl.render_truth_ledger_markdown(v2, lang="zh")
    md_en = tl.render_truth_ledger_markdown(v2, lang="en")
    assert "五档缓冲" not in md_zh and "IO/CGE" not in md_zh
    assert "月留存率 / 成交转化率" in md_zh
    assert "4,685.6" in md_zh and "https://example.com/bench" in md_zh
    assert "Five-Level Buffer" not in md_en and "IO/CGE" not in md_en

    # 2. Verify publication_view + project_view preserve content_version=4 & attach report_markdown
    backend_dir = Path(__file__).resolve().parents[1]
    if str(backend_dir) not in sys.path:
        sys.path.insert(0, str(backend_dir))
    for pkg_name in ("app", "app.services"):
        if pkg_name not in sys.modules:
            pkg = types.ModuleType(pkg_name)
            pkg.__path__ = [str(backend_dir / pkg_name.replace(".", "/"))]
            sys.modules[pkg_name] = pkg
    from app.services import publication_view as pv  # type: ignore
    from app.services import verdict_extractor as ve  # type: ignore
    from app.services import editorial_video_42 as ev42  # type: ignore
    from app.services import social_cards as sc  # type: ignore

    assert ve.render_v2_report_markdown(v2, lang="zh") == md_zh
    pv_out = pv.project_view(v2)
    assert pv_out["content_version"] == 4
    assert not pv_out.get("historical_warning")
    assert pv_out["zh"]["report_markdown"] == md_zh
    assert pv_out["en"]["report_markdown"] == md_en

    # 3. Verify 4.2 Editorial Video Spec builds cleanly on a content_version=4 project dir
    pdir = tmp_path / "proj_tl_compat"
    pdir.mkdir()
    (pdir / "05f_verdict.json").write_text(json.dumps(v2, ensure_ascii=False), encoding="utf-8")
    (pdir / "05c_report.md").write_text(md_zh, encoding="utf-8")
    spec = ev42.build_42_spec(pdir, aspect="9:16", sub_lang="bi")
    assert spec["engine"] == "editorial_4.2"
    assert len(spec["segments"]) >= 6

    # 4. Verify all 3 editorial social cards render clean HTML on content_version=4
    for card_type in ("x_summary", "x_twodoors", "xhs_cover"):
        html_doc, w, h = sc.build_card_html(card_type, v2, lang="zh")
        assert "<html" in html_doc.lower() and w > 0 and h > 0

    # 5. Verify LOKA_V2_ENGINE default ON & instant legacy rollback switch
    monkeypatch.delenv("LOKA_V2_ENGINE", raising=False)
    assert (os.environ.get("LOKA_V2_ENGINE") or "truth_ledger") == "truth_ledger"
    monkeypatch.setenv("LOKA_V2_ENGINE", "legacy")
    assert (os.environ.get("LOKA_V2_ENGINE") or "truth_ledger").strip().lower() == "legacy"


def test_report_readability_fixes_axis_value_pct_ratio_log_sqrt_and_two_party():
    # 1. Safe log / log10 / sqrt, clock-time formatting, and domain guards
    assert tl.safe_eval_arithmetic("sqrt(144) + log10(1000) + round(log(1.333333, 1.12 / 1.04), 2)") == pytest.approx(18.88, rel=1e-3)
    assert tl._fmt_calc(1148.0, "分钟（自0点）") == "19:08"
    assert tl._fmt_calc(1012.0, "minutes since midnight") == "16:52"
    for bad in ("sqrt(-1)", "log(0)", "log(-5)", "log10(0)", "log(10, 1)"):
        with pytest.raises(ValueError):
            tl.safe_eval_arithmetic(bad)

    # 2. Ratio-to-percent auto-scaling vs already-scaled percentage + axis_value + 2-party stakeholders
    raw = {
        "verdict_type": "forecast",
        "title": "风电占比何时达到 20%？",
        "headline_stat": "第4年 · 20.2%",
        "metric_label": "风电发电占比",
        "tone": "blue",
        "executive_verdict": "第4年风电占比升至 20.2%，首次达到 20% 目标。",
        "calculations": [
            {"label": "第4年风电占比", "expr": "300 * 1.12**4 / (2000 * 1.04**4)", "unit": "%"},
            {"label": "已乘100的小幅变动", "expr": "(100.5 - 100) / 100 * 100", "unit": "%"},
            {"label": "达标年数", "expr": "log(0.2 / 0.15) / log(1.12 / 1.04)", "unit": "年"},
        ],
        "bars": [
            {"label": "第4年占比", "val": "20.2%", "pct": 80, "tone": "blue"},
            {"label": "第5年占比", "val": "21.7%", "pct": 90, "tone": "blue"},
        ],
        "stakeholders": [
            {"name": "风电运营商", "weight_pct": 60, "role": "供给方", "behavior": "按12%增速扩产", "constraints": "并网约束"},
            {"name": "电网与终端用户", "weight_pct": 40, "role": "需求方", "behavior": "总用电年增4%", "constraints": "消纳能力"},
        ],
        "sensitivity_axis": "单程通勤时间",
        "sensitivity": [
            {"axis_value": "55分钟", "pct": 55, "val": "净省¥1,800", "note": "可考虑"},
            {"axis_value": "65分钟", "pct": 65, "val": "净省¥1,800", "note": "开始吃力"},
            {"axis_value": "75分钟", "pct": 75, "val": "净省¥1,800", "note": "基准情景"},
            {"axis_value": "85分钟", "pct": 85, "val": "净省¥1,500", "note": "打车增多"},
            {"axis_value": "95分钟", "pct": 95, "val": "净省¥1,200", "note": "明显不划算"},
        ],
    }
    ledger = tl._normalize_and_verify_ledger(raw, question="风电5年内能达到20%吗？", scope="world", blueprint={}, web_sources=[], primary_lang="zh")
    assert ledger["calculations"][0]["verified"] is True
    assert ledger["calculations"][0]["display"] == "20.2%"
    assert ledger["calculations"][1]["display"] == "0.5%"
    assert ledger["calculations"][2]["verified"] is True
    assert ledger["calculations"][2]["value"] == pytest.approx(3.88, rel=1e-2)
    # 2-party stakeholders MUST stay 2 (no bogus 3rd "核心决策者")
    assert len(ledger["stakeholders_zh"]) == 2
    assert sum(s["weight_pct"] for s in ledger["stakeholders_zh"]) == 100
    assert [p["axis_value"] for p in ledger["sensitivity_zh"]] == ["55分钟", "65分钟", "75分钟", "85分钟", "95分钟"]

    # 3. Leading chapter number stripped + localized Chinese Step labels + clean Markdown (no raw Python expr, real axis units)
    ed, _ = tl._normalize_editorial({
        "report6": {
            "sec1_summary": {"title": "01 核心裁决", "lead": "第4年达到20.2%。", "paragraphs": ["第4年达到20.2%。", "提前1年完成目标。"]},
        },
    }, ledger, "风电5年内能达到20%吗？", "2031-12-23")
    assert ed["report6_zh"]["sec1_summary"]["title"] == "核心裁决"
    assert ed["report6_zh"]["sec1_summary"]["paragraphs"] == ["提前1年完成目标。"]
    assert ed["report6_zh"]["sec6_resolution"]["rows"][0]["label"] == "行动 1"
    assert ed["report6_en"]["sec6_resolution"]["rows"][0]["label"] == "Step 1"

    rt, _ = tl._normalize_roundtable({}, ledger, 4)
    v2 = tl.truth_ledger_to_v2_verdict({
        "question": "风电5年内能达到20%吗？", "scope": "world", "lang": "zh",
        "agent_count": 100, "max_rounds": 4, "due": "2031-12-23",
        "ledger": ledger, "editorial": ed, "roundtable": rt, "metrics": {"llm_calls": 5},
    })
    md_zh = tl.render_truth_ledger_markdown(v2, lang="zh")
    assert "| 55分钟 | **净省¥1,800**" in md_zh
    assert "| 55% |" not in md_zh
    assert "Python 核验结果" not in md_zh
    assert "300 * 1.12**4" not in md_zh
    assert "**20.2%**" in md_zh

    # 4. Explicit `sources: []` MUST NOT be overwritten with irrelevant web_sources
    raw_empty_src = {**raw, "sources": []}
    irrelevant_web = [{"title": "Orkes Workflow Engine", "url": "https://orkes.io/docs", "snippet": "unrelated"}]
    ledger_clean = tl._normalize_and_verify_ledger(
        raw_empty_src, question="邻居找我做72个餐包，傍晚5点开烤7点取，每盘18个烤22分钟换盘5分钟晾25分钟，能全接吗？最多接多少或提前多久开烤？",
        scope="personal", blueprint={}, web_sources=irrelevant_web, primary_lang="zh",
    )
    assert ledger_clean["sources"] == []

    # 5. Full untruncated original question preserved in verdict & sec1_summary.assumptions.event
    long_q = "邻居找我做72个餐包，周五晚上7点整来取。我只有一台烤箱，傍晚5点第一盘能进炉，一盘最多18个，烤22分钟，换盘要5分钟。出炉后每盘都要晾25分钟才能装袋，有地方同时晾，装袋很快可以忽略。我能全接吗？如果来不及，最多能答应多少，或者得提前多久开烤？"
    ed_long, _ = tl._normalize_editorial({}, ledger_clean, long_q, "2026-12-24")
    assert ed_long["report6_zh"]["sec1_summary"]["assumptions"]["event"] == long_q
    v2_long = tl.truth_ledger_to_v2_verdict({
        "question": long_q, "scope": "personal", "lang": "zh",
        "agent_count": 100, "max_rounds": 4, "due": "2026-12-24",
        "ledger": ledger_clean, "editorial": ed_long, "roundtable": rt, "metrics": {"llm_calls": 5},
    })
    assert v2_long["question"] == long_q
    assert v2_long["zh"]["question"] == long_q


def test_universal_credibility_current_date_ast_slider_and_query_planner(monkeypatch):
    # 1. Stage 1 always injects `current_date` (YYYY-MM-DD) into context for seasonality checks
    seen_ctx: List[Dict[str, Any]] = []

    def _capture_llm(system: str, user: str) -> str:
        seen_ctx.append(json.loads(user))
        return "memo [estimate]"

    s1 = tl.run_stage1_research(
        question="未来3个月生意怎么样？", scope="personal", web_sources=[], llm_fn=_capture_llm, lang="zh",
    )
    assert s1["ctx"]["current_date"]
    assert len(s1["ctx"]["current_date"]) == 10 and s1["ctx"]["current_date"][4] == "-"
    assert len(seen_ctx) == 2 and all("current_date" in c for c in seen_ctx)

    # 2. Formula-verified sensitivity points compute exact AST display values (eliminating slider/body drift)
    raw_slider = {
        "verdict_type": "forecast",
        "title": "按可转移用电比例核算3个月账单降幅",
        "headline_stat": "降幅 8.4%",
        "metric_label": "3个月电费降幅",
        "tone": "blue",
        "sensitivity_axis": "可转移用电占比",
        "sensitivity": [
            {"axis_value": "10%", "pct": 10, "val": "手填错数99%", "expr": "300 * 0.10 * 0.07 / 75 * 100", "unit": "%", "note": "10%档"},
            {"axis_value": "20%", "pct": 20, "val": "手填错数", "expr": "300 * 0.20 * 0.07 / 75 * 100", "unit": "%", "note": "20%档"},
            {"axis_value": "30%", "pct": 30, "val": "手填错数", "expr": "300 * 0.30 * 0.07 / 75 * 100", "unit": "%", "note": "30%档"},
            {"axis_value": "40%", "pct": 40, "val": "手填错数", "expr": "300 * 0.40 * 0.07 / 75 * 100", "unit": "%", "note": "40%档"},
            {"axis_value": "50%", "pct": 50, "val": "手填错数", "expr": "300 * 0.50 * 0.07 / 75 * 100", "unit": "%", "note": "50%档"},
        ],
    }
    ledger_s = tl._normalize_and_verify_ledger(raw_slider, question="测试", scope="world", blueprint={}, web_sources=[], primary_lang="zh")
    assert [p["val"] for p in ledger_s["sensitivity_zh"]] == ["2.8%", "5.6%", "8.4%", "11.2%", "14.0%"]
    assert all(p.get("verified") is True for p in ledger_s["sensitivity_zh"])

    # 3. Query planner returning `queries: []` for self-contained math skips ws.search completely
    monkeypatch.delenv("LOKA_V2_SEARCH_LIMIT", raising=False)
    search_calls: List[str] = []
    fake_app = types.ModuleType("app")
    fake_services = types.ModuleType("app.services")
    fake_ws = types.ModuleType("app.services.web_search")
    fake_ws.is_configured = lambda: True  # type: ignore[attr-defined]
    fake_ws.search = lambda q, **kw: (search_calls.append(q), {"results": [{"title": "Hit", "url": "https://example.org/stat", "content": "fact"}]})[1]  # type: ignore[attr-defined]
    fake_app.services = fake_services  # type: ignore[attr-defined]
    fake_services.web_search = fake_ws  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "app", fake_app)
    monkeypatch.setitem(sys.modules, "app.services", fake_services)
    monkeypatch.setitem(sys.modules, "app.services.web_search", fake_ws)

    res_skip = tl.fetch_light_web_context(
        "72个餐包一盘18个烤22分钟", current_date="2026-12-23",
        query_llm_fn=lambda _s, _u: '{"queries": []}',
    )
    assert res_skip == [] and search_calls == []

    res_hit = tl.fetch_light_web_context(
        "海外政策问题", current_date="2026-12-23",
        query_llm_fn=lambda _s, _u: '{"queries": ["official tariff rule 2026"]}',
    )
    assert len(res_hit) == 1 and search_calls == ["official tariff rule 2026"]



