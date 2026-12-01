"""Select and render report findings backed by settled scenario results."""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Callable, Dict, Optional

logger = logging.getLogger(__name__)

CompleteFn = Callable[[str, str], str]


def _candidate_findings(results):
    scenarios = results.get("scenarios") or []
    if not scenarios:
        return []
    baseline = scenarios[0]
    originals = {(m["label"], m["unit"]): m["value"] for m in baseline["metrics"]}
    comparisons = []
    for scenario in scenarios:
        for metric in scenario["metrics"]:
            name, unit = metric["label"], metric["unit"]
            observed = metric["value"]
            reruns = metric.get("reruns")
            if reruns:
                values = [observed, *reruns]
                if min(values) != max(values):
                    comparisons.append({
                        "scenario": scenario["label"], "metric": name, "unit": unit,
                        "observed": observed, "reruns": reruns,
                    })
            elif scenario is not baseline and unit in ("ratio", "money") and (name, unit) in originals:
                before = originals[name, unit]
                if before != observed:
                    comparisons.append({
                        "baseline": baseline["label"], "scenario": scenario["label"], "metric": name,
                        "unit": unit, "baseline_value": before, "observed": observed,
                    })
    return comparisons[:16]


def _render_finding(finding, fmt_value, zh):
    scenario, metric, unit = (finding[k] for k in ("scenario", "metric", "unit"))
    if "reruns" in finding:
        values = [finding["observed"], *finding["reruns"]]
        low, high = (fmt_value(v, unit) for v in (min(values), max(values)))
        if zh:
            return f"「{scenario}」的「{metric}」在各次筛选中介于 {low} 至 {high}。"
        return f"In {scenario}, {metric} ranged from {low} to {high} across the assignment runs."

    baseline = finding["baseline"]
    before, after = finding["baseline_value"], finding["observed"]
    delta = after - before
    delta_unit = "pp" if unit == "ratio" else unit
    change = fmt_value(abs(delta), delta_unit).lstrip("+")
    if zh:
        direction = "高" if delta > 0 else "低"
        return f"「{scenario}」的「{metric}」较「{baseline}」{direction} {change}。"
    direction = "higher" if delta > 0 else "lower"
    return f"In {scenario}, {metric} was {change} {direction} than in {baseline}."


def report_highlights(question, results, fmt_value, complete_fn=None, *, lang="zh"):
    """The model can prioritize known finding IDs. All shown text comes from Python."""
    facts = _candidate_findings(results)
    if not facts:
        return []
    by_id = {str(index): fact for index, fact in enumerate(facts, 1)}
    picked = list(by_id)[:2]
    if complete_fn is not None:
        payload = {
            "comparisons": by_id,
            "repetitions": results.get("repetitions"),
        }
        prompt = "Question:\n" + question + "\n\n" + json.dumps(payload, ensure_ascii=False)
        try:
            raw = complete_fn(
                'Pick up to two findings most relevant to the original question. '
                'Return JSON only, in the form {"highlight_ids": ["1", "2"]}. '
                'Use only IDs from comparisons.',
                prompt,
            ).strip()
            raw = raw.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            selected = json.loads(raw).get("highlight_ids")
            if isinstance(selected, list):
                valid = [key for key in selected if isinstance(key, str) and key in by_id]
                picked = list(dict.fromkeys(valid))[:2] or picked
        except (AttributeError, ValueError):
            pass
        except Exception as exc:  # noqa: BLE001
            logger.warning("Report highlight selection failed: %s", exc)
    return [_render_finding(by_id[key], fmt_value, lang == "zh") for key in picked]


def _parse_json_obj(raw: str) -> Optional[Dict[str, Any]]:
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


def _narrative_sys_prompt(engine_kind: str, lang: str) -> str:
    zh = lang == "zh"
    kind_desc = {
        "experiment": "受控对照盲测实验" if zh else "controlled factorial blind audit experiment",
        "survey": "合成受众问卷与定价弹性调研" if zh else "synthetic audience survey and pricing elasticity study",
        "sandbox": "多轮交互博弈/撮合/传播沙盘推演" if zh else "multi-round interactive sandbox simulation",
    }.get(engine_kind, engine_kind)
    if zh:
        return (
            f"你是一位顶级战略咨询与实证研究主笔（风格对标《经济学人》与麦肯锡深度研报），正在为一份「{kind_desc}」撰写深度分析正文。\n\n"
            "严格铁律：\n"
            "1. **绝对数据锚定**：引用的每一个数字、比例、价格、轮次、人数，必须原样来自下方 FACTS JSON；绝不编造任何外部统计或新数字。\n"
            "2. **讲透因果与反常识洞察**：不要机械复述表格！解释“为什么会出现这种分化/出清/拥堵/背离”、背后隐藏的激励或心理机制是什么、对决策者意味着什么。\n"
            "3. **文风扎实有厚度**：每章写 2 段有判断力的深度分析（每段 90–160 字，自然加粗关键判断），杜绝空洞套话。\n"
            "4. **只返回严格 JSON**，包含 5 个字符串字段（段落间用 \\n\\n 分隔，不要包含 ## 标题）：\n"
            '{"sec1_prose": "第1章核心结论深度解读", "sec2_prose": "第2章演化/分群/维度深度分析", '
            '"sec3_prose": "第3章关键拐点/定价弹性/终局深读", "sec4_prose": "第4章现实摩擦与参与方心理复盘", '
            '"sec5_prose": "第5章可执行决策清单（3-4条，用 - **小标题**：具体动作 格式）"}'
        )
    return (
        f"You are a senior strategy consultant (Economist / McKinsey style) authoring analytical prose for a {kind_desc}.\n"
        "STRICT RULES:\n"
        "1. Zero hallucination: cite ONLY numbers present verbatim in FACTS JSON.\n"
        "2. Explain mechanisms and counterintuitive tradeoffs rather than repeating tables.\n"
        "3. Write 2 substantive paragraphs per section (70–130 words each).\n"
        "4. Return ONLY valid JSON with 5 string fields (separate paragraphs with \\n\\n, no ## headings): "
        '{"sec1_prose": "...", "sec2_prose": "...", "sec3_prose": "...", "sec4_prose": "...", "sec5_prose": "3-4 bullets as - **Title**: concrete action"}'
    )


def synthesize_narrative(
    engine_kind: str,
    question: str,
    facts: Dict[str, Any],
    complete_fn: Optional[CompleteFn],
    lang: str = "zh",
) -> Dict[str, str]:
    """Generate grounded consulting-grade prose for Sections 1–5. Returns {} on fallback."""
    if complete_fn is None:
        return {}
    try:
        facts_json = json.dumps(facts, ensure_ascii=False)
        if len(facts_json) > 12000:
            facts_json = facts_json[:12000] + "…"
        user_p = (
            f"Original Question:\n{question}\n\n"
            f"FACTS JSON (ground truth computed by Python — cite ONLY these numbers):\n{facts_json}\n\n"
            "Write the 5-section analytical prose JSON."
        )
        raw = complete_fn(_narrative_sys_prompt(engine_kind, lang), user_p)
        obj = _parse_json_obj(raw)
        if not obj:
            return {}
        out: Dict[str, str] = {}
        for k in ("sec1_prose", "sec2_prose", "sec3_prose", "sec4_prose", "sec5_prose"):
            v = obj.get(k)
            if isinstance(v, str) and v.strip():
                cleaned = re.sub(r"^#{1,3}\s+.*$", "", v.strip(), flags=re.MULTILINE).strip()
                if cleaned:
                    out[k] = cleaned
        return out
    except Exception as exc:  # noqa: BLE001
        logger.warning("narrative_writer(%s) failed: %s", engine_kind, exc)
        return {}

