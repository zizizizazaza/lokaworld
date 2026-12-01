"""
narrative_writer.py — Grounded LLM analytical prose generator for experiment,
survey, and sandbox reports.

Takes ONLY Python-computed facts/tables/quotes and generates rich, consulting-grade
narrative paragraphs for Sections 1–5 so that all simulation engines match the
analytical depth and reading experience of Personal Decision (report_v2.py),
without ever hallucinating numbers.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Callable, Dict, Optional

logger = logging.getLogger(__name__)

CompleteFn = Callable[[str, str], str]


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


def _sys_prompt(engine_kind: str, lang: str) -> str:
    zh = lang == "zh"
    kind_desc = {
        "experiment": "受控对照盲测实验" if zh else "controlled factorial blind audit experiment",
        "survey": "合成受众问卷与定价弹性调研" if zh else "synthetic audience survey and pricing elasticity study",
        "sandbox": "多轮交互博弈/撮合/传播沙盘推演" if zh else "multi-round interactive sandbox simulation",
    }.get(engine_kind, engine_kind)

    if zh:
        return (
            f"你是一位顶级战略咨询与实证研究主笔（风格对标《经济学人》与麦肯锡深度研报），"
            f"正在为一份「{kind_desc}」撰写深度分析正文。\n\n"
            "严格铁律：\n"
            "1. **绝对数据锚定**：你引用的每一个数字、比例、价格、轮次、人数，必须原样来自下方提供的 FACTS JSON；绝不允许编造任何外部统计、行业均值或新数字。\n"
            "2. **讲透因果与反常识洞察**：不要机械复述表格！要解释“为什么会出现这种分化/背离/出清/扩散”、背后隐藏的行为心理或经济机制是什么、对决策者意味着什么。\n"
            "3. **文风凝练有厚度**：每章写 2 段扎实、有判断力的分析散文（每段 90–160 字，可穿插自然加粗关键词），像真顾问写给决策者的深度备忘录，杜绝空洞套话。\n"
            "4. **只返回严格 JSON**，包含以下 5 个字符串字段（段落间用 \\n\\n 分隔，不要包含 ## 标题）：\n"
            '{"sec1_prose": "第1章核心结论深度解读（2段：先点破核心发现与机制，再讲战略含义与关键权衡）", '
            '"sec2_prose": "第2章维度/人群/演化轨迹深度分析（2段：拆解分化原因与结构性规律）", '
            '"sec3_prose": "第3章关键拐点/定价弹性/交叉组合深读（1-2段：挖掘反常识权衡或最优解边界）", '
            '"sec4_prose": "第4章现实摩擦与参与方心理复盘（1-2段：提炼原声/评审理由/出招日志背后的真实卡点）", '
            '"sec5_prose": "第5章可执行决策清单与核实重点（3-4条结构化建议，用 - **小标题**：具体动作 格式）"}'
        )

    return (
        f"You are a senior strategy consultant and empirical research writer (Economist / McKinsey style) "
        f"authoring the analytical prose for a {kind_desc}.\n\n"
        "STRICT RULES:\n"
        "1. **Zero Hallucination**: Every number, percentage, price, or count you cite MUST come verbatim from the FACTS JSON below. Never invent external stats.\n"
        "2. **Explain Mechanisms, Not Just Tables**: Do not mechanically repeat numbers. Explain *why* the divergence, tradeoff, clearing price, or diffusion pattern occurred and what it implies for the decision-maker.\n"
        "3. **Substantive Depth**: Write 2 crisp, insightful paragraphs per section (70–130 words each) with bold key phrases — publication-grade memo prose, zero filler.\n"
        "4. **Return ONLY valid JSON** with 5 string fields (separate paragraphs with \\n\\n, no ## headings):\n"
        '{"sec1_prose": "...", "sec2_prose": "...", "sec3_prose": "...", "sec4_prose": "...", "sec5_prose": "3-4 actionable bullets formatted as - **Title**: concrete step"}'
    )


def synthesize_narrative(
    engine_kind: str,
    question: str,
    facts: Dict[str, Any],
    complete_fn: Optional[CompleteFn],
    lang: str = "zh",
) -> Dict[str, str]:
    """Generate grounded analytical prose for Sections 1–5.

    Returns {} on failure or when complete_fn is None so callers cleanly fall back.
    """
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
        raw = complete_fn(_sys_prompt(engine_kind, lang), user_p)
        obj = _parse_json(raw)
        if not obj:
            return {}
        out: Dict[str, str] = {}
        for k in ("sec1_prose", "sec2_prose", "sec3_prose", "sec4_prose", "sec5_prose"):
            v = obj.get(k)
            if isinstance(v, str) and v.strip():
                # Strip any accidental markdown H1/H2 headers the model might emit
                cleaned = re.sub(r"^#{1,3}\s+.*$", "", v.strip(), flags=re.MULTILINE).strip()
                if cleaned:
                    out[k] = cleaned
        return out
    except Exception as e:  # noqa: BLE001
        logger.warning(f"narrative_writer({engine_kind}) failed: {e}")
        return {}
