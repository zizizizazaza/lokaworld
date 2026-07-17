"""
Scoping service (Phase 1.5) — turn a raw topic into a confirmed SimulationScope.

Wizard flow (plan-lokaworld.md §5):
  ① analyze_topic  — LLM reads the topic → summary / scale / domains /
                     suggested angle / suggested geo level / needs-population
  ② build_scope    — assemble the confirmed scope: for organization angles,
                     build the org tree (template + LLM-extend + user edits);
                     attach geo + optional reaction population; pick engine.

The LLM analysis is injectable (`analyze_fn`) so this is unit-testable; the
default hits the LLM adapter. Geo construction (which states/districts) is the
caller/frontend's job — analysis only *suggests* a level.
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable, Dict, Optional

try:
    from .population_models import Angle, GeoScope, SimulationScope
    from . import org_builder as ob
except ImportError:  # standalone (tests)
    from population_models import Angle, GeoScope, SimulationScope
    import org_builder as ob

AnalyzeFn = Callable[[str, str], str]   # (system, user) -> text
_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)

_ANALYZE_SYS = (
    "你是模拟需求分析助手。阅读一个话题，判断模拟角度、领域、地理粒度、是否需要民众反应，"
    "并【为人群模拟设计与该话题真实相符的人口边缘分布和投票问题】。\n"
    "角度选择原则：看【谁的行为决定结果】——民意/消费/选举由人群决定用 population；"
    "政策由政府部门决定用 government；企业经营决策用 company；NGO/基金会用 institution；"
    "IPO 涨跌、资产价格、资金流向由投资者群体决定，用 market（投委会/买方研究/宏观策略/"
    "风控/交易做市/散户情绪），不要套 institution。\n"
    "关键约束：\n"
    "1) marginals 必须匹配话题所属【国家/地区/人群】——美国话题就用美国的地区划分"
    "(Northeast/Midwest/South/West)、党派倾向(Democrat/Republican/Independent)、种族等，"
    "绝不能套用中国的华东/华南等；每个维度各桶占比之和≈1。\n"
    "2) poll 必须是该话题真实的选择题——选举就用真实的候选人/党派 + 未决定，"
    "不要用无意义的『支持/中立/反对』；定价话题用会买/可能/不买；政策话题才用支持/反对。\n"
    "3) LANGUAGE: all output string values (summary, domains, marginals dimension "
    "and bucket names, poll question and options) MUST be written in ENGLISH — "
    "the product's output language.\n"
    "只输出 JSON，不要多余文字。"
)


def _analyze_user(topic: str) -> str:
    return (
        f"话题：{topic}\n输出 JSON：\n"
        "{\n"
        '  "summary": "<一句话概括>",\n'
        '  "scale": "small|medium|large",\n'
        '  "domains": ["<相关领域>"],\n'
        '  "suggested_angle": "population|company|government|institution|market",\n'
        '  "suggested_geo_level": "none|country|state|district",\n'
        '  "needs_population": true|false,\n'
        '  "horizon_weeks": <整数或null>,  // 话题里若明确/隐含时间窗口，折算成周数(如一个季度≈12、一年≈52、赛事窗口按实际)；没提到就填 null\n'
        '  "marginals": {"<维度>": {"<桶>": <占比0~1>}},  // 贴合该国真实人口，含地区/年龄/性别等，选举可加党派\n'
        '  "poll": {"question": "<面向受访者的真实问题>", "options": ["<真实选项>"]}\n'
        "}"
    )


def analyze_topic(topic: str, *, analyze_fn: Optional[AnalyzeFn] = None) -> Dict[str, Any]:
    """
    Analyze a topic into a structured hint dict. Falls back to safe defaults
    (population angle, medium scale) when no LLM is available or parsing fails.
    """
    default = {"summary": topic, "scale": "medium", "domains": [],
               "suggested_angle": "population", "suggested_geo_level": "none",
               "needs_population": True, "marginals": {}, "poll": {},
               "horizon_weeks": None}
    if analyze_fn is None:
        try:
            from .llm_adapter import complete as analyze_fn  # type: ignore
        except ImportError:
            try:
                from llm_adapter import complete as analyze_fn  # type: ignore
            except ImportError:
                return default
    try:
        raw = analyze_fn(_ANALYZE_SYS, _analyze_user(topic))
    except Exception:
        return default
    m = _JSON_RE.search(raw or "")
    if not m:
        return default
    try:
        obj = json.loads(m.group(0))
    except (ValueError, TypeError):
        return default
    return {**default, **{k: obj[k] for k in default if k in obj}}


def resolve_angle(value: Any) -> Angle:
    try:
        return Angle(str(value).strip().lower())
    except (ValueError, AttributeError):
        return Angle.POPULATION


def build_scope(
    topic: str,
    angle: Angle,
    *,
    analysis: Optional[Dict[str, Any]] = None,
    geo: Optional[GeoScope] = None,
    attach_population: bool = False,
    population_spec: Optional[Dict[str, Any]] = None,
    engine: Optional[str] = None,
    org_extend_fn: Optional[ob.ExtendFn] = None,
    org_user_edits: Optional[Dict[str, Any]] = None,
    template_base=None,
) -> SimulationScope:
    """
    Assemble the confirmed SimulationScope. For organization angles the org
    tree is built here (template + LLM-extend + user edits). Engine defaults:
    population→survey, organization→both (decision dynamics + reaction survey).
    """
    org_tree = None
    if angle.is_organization:
        org_tree = ob.build_org_tree(
            angle, topic=topic, extend_fn=org_extend_fn,
            user_edits=org_user_edits, template_base=template_base,
        )

    if engine is None:
        engine = "both" if angle.is_organization else "survey"

    return SimulationScope(
        topic=topic,
        analysis=analysis or {},
        angle=angle,
        geo=geo,
        org_tree=org_tree,
        attach_population=attach_population or (angle == Angle.POPULATION),
        population_spec=population_spec,
        engine=engine,
    )


def scope_from_topic(
    topic: str, *,
    analyze_fn: Optional[AnalyzeFn] = None,
    **build_kwargs,
) -> Dict[str, Any]:
    """Convenience: analyze → draft scope using the suggested angle."""
    analysis = analyze_topic(topic, analyze_fn=analyze_fn)
    angle = resolve_angle(analysis.get("suggested_angle"))
    scope = build_scope(topic, angle, analysis=analysis, **build_kwargs)
    return {"analysis": analysis, "scope": scope}


_STRUCT_SYS = (
    "你为组织级模拟提议决策核心的层级结构。给定话题和角度，输出 JSON 数组，"
    "每项 {\"name\":\"单位名\",\"mandate\":\"职责一句话\",\"children\":[\"下属局/组名\"]}。"
    "规则：1) 单位必须是该话题所属国家/公司【真实相关】的部委/部门（≤10 个，"
    "children 只给最相关的下属单位，可为空数组）；与话题无关的不要列。"
    "2) 【输出语言必须跟随话题语言】——英文话题输出英文的 name/mandate/children"
    "（如 Revenue Management Dept），中文话题才输出中文；绝不混用。只输出 JSON 数组。"
)


def propose_structure(topic: str, angle: Any, *, marginals: Optional[Dict[str, Any]] = None,
                      complete_fn: Optional[AnalyzeFn] = None) -> list:
    """The editable hierarchy shown to the user before a run.

    ALWAYS the LLM-proposed ministries/departments (+sub-units) for THIS
    topic — Step 1 is the decision core, so it shows ORGANIZATIONS for every
    angle. Population-angle topics used to surface the classifier's
    demographic segments here instead, which the frontend rendered under the
    "Core Organizations" title ("Bottom 10%", "Northeast", …). The crowd's
    composition still rides `marginals` (kept in the analyze-topic payload,
    drives agent amplification) — it just isn't presented as the decision
    core. Empty list on failure — the run then proceeds exactly as an
    unconfirmed run would. `marginals` is unused now but kept for signature
    compatibility.
    """
    a = str(getattr(angle, "value", angle) or "").lower()
    # Person/population topics still get an ORG decision core (who governs /
    # regulates / responds to the shock) — feeding "population" into the
    # prompt nudged the LLM back toward segments.
    if a in ("population", "", "person"):
        a = "organization"
    if complete_fn is None:
        try:
            from .llm_adapter import complete as complete_fn  # type: ignore
        except ImportError:
            return []
    try:
        raw = complete_fn(_STRUCT_SYS, f"话题：{topic}\n角度：{a}\n输出 JSON 数组。")
        m = _JSON_RE.search(raw or "")
        # structure is an array — search for it explicitly
        import re as _re
        m2 = _re.search(r"\[.*\]", raw or "", _re.DOTALL)
        arr = json.loads(m2.group(0)) if m2 else []
    except Exception:
        return []
    out = []
    for it in arr if isinstance(arr, list) else []:
        if isinstance(it, dict) and it.get("name"):
            out.append({"name": str(it["name"]), "mandate": str(it.get("mandate") or ""),
                        "children": [str(c) for c in (it.get("children") or []) if str(c).strip()]})
    return out[:12]
