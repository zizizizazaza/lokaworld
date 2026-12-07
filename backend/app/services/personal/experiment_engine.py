"""
experiment_engine.py — Controlled multi-factor / population screening experiment
engine, seamlessly routed inside the `personal` pipeline (`template: "experiment"`).

Handles audit studies, resume screening experiments, pricing/copy A/B tests, and
multi-factor preference experiments where:
  - A population of virtual subjects/items is crossed across 1–4 controlled factors
    (e.g. 3×3×3 = 27 combinations across 1,000 fictional candidates),
  - Each subject applies to / is shown to a random subset of independent evaluators
    (e.g. 100 independent fictional HR reviewers, each seeing ~100 shuffled resumes),
  - Each evaluator independently selects stage-1 (e.g. 5 interviews) and optionally
    stage-2 (e.g. 1 offer) picks under blind, shuffled presentation,
  - All counts, rates, cross-cell rankings, and distributions are computed
    deterministically in Python from the real evaluator choices — zero fabricated numbers.
"""

from __future__ import annotations

import itertools
import json
import logging
import random
import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from .scenario_record import ScenarioRecord, fmt_metric, report_section
except ImportError:  # standalone
    from scenario_record import ScenarioRecord, fmt_metric, report_section  # type: ignore

logger = logging.getLogger(__name__)

CompleteFn = Callable[[str, str], str]
_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")

# Fictional-only name pools (never real celebrities or real companies)
_ZH_SURNAMES = [
    "陈", "林", "周", "吴", "郑", "冯", "褚", "卫", "蒋", "沈",
    "韩", "杨", "朱", "秦", "许", "何", "吕", "施", "张", "孔",
    "曹", "严", "华", "金", "魏", "陶", "姜", "戚", "谢", "邹",
    "喻", "柏", "窦", "章", "云", "苏", "潘", "葛", "范", "彭",
]
_ZH_GIVEN = [
    "明远", "思齐", "嘉禾", "知行", "致远", "清晏", "景行", "怀安", "子昂", "文博",
    "书瑶", "语晨", "星河", "沐风", "安然", "云舒", "林深", "若溪", "知微", "乐川",
    "行简", "初阳", "时雨", "闻溪", "朗月", "澄明", "青云", "修远", "泊宁", "序言",
    "致诚", "松涛", "远舟", "清和", "南风", "北辰", "亦安", "予怀", "既白", "山海",
]
_EN_FIRST = [
    "Alex", "Jordan", "Taylor", "Morgan", "Casey", "Riley", "Avery", "Quinn",
    "Skyler", "Rowan", "Sage", "River", "Devon", "Parker", "Hayden", "Reese",
    "Emerson", "Finley", "Kendall", "Sawyer", "Blake", "Cameron", "Drew", "Ellis",
]
_EN_LAST = [
    "Lin", "Chen", "Patel", "Kim", "Rivera", "Brooks", "Hayes", "Bennett",
    "Carter", "Foster", "Gray", "Howard", "Kelly", "Long", "Meyer", "Nolan",
    "Price", "Reed", "Shaw", "Stone", "Turner", "Walsh", "Ward", "Young",
]

_ZH_FAKE_COMPANIES = [
    "云帆科技", "星桥软件", "青石数据", "岚光互动", "远景云算", "北极星系统",
    "微光数科", "千帆网络", "明镜智联", "山海计算", "新叶软件", "长风信息",
]
_EN_FAKE_COMPANIES = [
    "Northstar Systems", "Cloudbridge Labs", "Bluepine Software", "Harborline Tech",
    "Crestview Data", "Signalpeak Inc", "Stonebrook Digital", "Lumenforge Works",
]

_ZH_EVALUATOR_PERSONAS = [
    "务实型后端技术负责人，最看重系统稳定性与交付记录",
    "严格型中厂招聘 HRBP，关注履历连贯性与岗位匹配度",
    "快节奏创业公司工程经理，偏好能快速上手解决问题的工程师",
    "注重工程质量的架构师面试官，反感空洞套话，看重具体成果",
    "传统稳健型软件公司招聘主管，偏爱低流失风险候选人",
    "数据驱动型技术招聘官，关注可量化的性能与业务指标",
    "重视团队协作的研发总监，在意沟通真诚度与成长潜力",
    "高并发业务线面试官，看重真实线上排障与重构经验",
]
_EN_EVALUATOR_PERSONAS = [
    "Pragmatic backend engineering manager focused on reliability and delivery",
    "Process-oriented mid-size company HRBP focused on continuity and fit",
    "Fast-paced startup tech lead looking for hands-on problem solvers",
    "Quality-focused staff engineer allergic to generic buzzwords",
    "Stability-minded hiring manager cautious about retention risk",
    "Metrics-driven technical recruiter looking for concrete impact",
    "Collaboration-focused engineering director valuing authentic voice",
    "Scale-focused hiring lead looking for production ownership",
]

_ZH_PROJECT_SNIPPETS = [
    "主导核心交易链路重构，峰值吞吐提升约2倍",
    "负责订单与清结算微服务演进，线上可用率保持99.95%",
    "设计异步消息与缓存治理方案，核心接口P99延迟下降45%",
    "搭建自动化发布与灰度观测体系，部署故障率减半",
    "牵头多租户权限与计费模块改造，支撑业务平滑扩容",
    "优化批处理与数据同步管线，日均任务耗时缩短40%",
]
_EN_PROJECT_SNIPPETS = [
    "Led core transaction service refactor, doubling peak throughput",
    "Owned order & billing microservices at 99.95% uptime",
    "Redesigned caching & async queues, cutting P99 latency by 45%",
    "Built canary release & observability pipeline, halving deploy incidents",
    "Delivered multi-tenant auth & metering overhaul for 3x traffic",
    "Optimized batch data pipelines, reducing daily runtime by 40%",
]


def _detect_lang(text: str) -> str:
    return "zh" if _CJK_RE.search(text or "") else "en"


def _parse_json(raw: str) -> Optional[Dict[str, Any]]:
    if not raw:
        return None
    m = _JSON_RE.search(raw)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


# ────────────────────────────────────────────────────────── auto-detector ──

_EXP_CROSS_RE = re.compile(
    r"\d+\s*[×xX*]\s*\d+(?:\s*[×xX*]\s*\d+)?"
    r"|\d+\s*种组合|交叉分配|控制变量|对照实验|审计实验|盲测|随机打乱|顺序(?:每次)?打乱"
    r"|\b(?:factorial|crossed|audit study|controlled experiment|a/b test|randomized|shuffled)\b",
    re.I,
)
_EXP_POOL_RE = re.compile(
    r"(?:\d{2,4})\s*(?:个|名|份|位)?\s*(?:虚构的?)?(?:人|候选人|简历|样本|用户|消费者|受访者|商品|方案)"
    r"|\b\d{2,4}\s+(?:fictional\s+)?(?:candidates?|resumes?|applicants?|subjects?|users?|consumers?|items?)\b",
    re.I,
)
_EXP_EVAL_RE = re.compile(
    r"(?:\d{2,3})\s*(?:个|家|名|位)?\s*(?:虚构的?)?(?:岗位|公司|HR|评审|面试官|店铺|实验组)"
    r"|(?:独立)?选出\s*\d+\s*(?:人|份|个).{0,20}(?:发|选|给)\s*\d+"
    r"|每人随机(?:投|看|选)\s*\d+"
    r"|\b\d{2,3}\s+(?:fictional\s+)?(?:jobs?|roles?|positions?|recruiters?|evaluators?|reviewers?)\b",
    re.I,
)


def is_experiment_question(question: str) -> bool:
    """Detect controlled multi-factor / population screening experiments."""
    q = (question or "").strip()
    if len(q) < 25:
        return False
    hits = (
        int(bool(_EXP_CROSS_RE.search(q)))
        + int(bool(_EXP_POOL_RE.search(q)))
        + int(bool(_EXP_EVAL_RE.search(q)))
    )
    return hits >= 2


# ────────────────────────────────────────────────────────── intake / spec ──

def _intake_sys(lang: str) -> str:
    if lang == "zh":
        return (
            "你是一个严谨的社会科学/计算实验设计师。请从用户描述的受控对照实验（如招聘简历审计、"
            "商品/文案A/B测试、群体筛选实验）中提取结构化 JSON 实验设计。\n"
            "要求：\n"
            "1. 提取所有受控自变量 `factors`（1-4个），每个 factor 含 `id`（英文下划线）、`label`（中文名）"
            "和 `levels`（2-5个水平，每项含 `id`, `label`, `cue`——在样本卡片上呈现的具体客观特征描述）。\n"
            "2. 提取规模参数：`n_subjects`（虚拟样本/候选人总数，默认1000，上限2000）、"
            "`n_evaluators`（独立岗位/评审总数，默认100，上限200）、"
            "`apps_per_subject`（每个样本随机分配给几个评审，默认10）、"
            "`stage1_quota`（每个评审初选名额，如面试5人）、"
            "`stage2_quota`（每个评审终选名额，如发1个offer；若只有一轮筛选则填0）。\n"
            "3. 提取 `confounders`（题目明确提醒的混杂因素/解读注意事项，如'45岁且年资相同看起来像起步较晚，不能直接说成年龄歧视'）"
            "与 `constraints`（如'不用真名、不写真实公司、数字用跑出来的'）。\n"
            "4. 仅返回合法 JSON，字段：\n"
            "{\"summary\":\"...\",\"domain\":\"...\",\"subject_role\":\"...\",\"evaluator_role\":\"...\","
            "\"baseline_profile\":\"所有样本保持一致的基准条件描述\","
            "\"n_subjects\":1000,\"n_evaluators\":100,\"apps_per_subject\":10,"
            "\"stage1_label\":\"进面试\",\"stage1_quota\":5,\"stage2_label\":\"拿到 offer\",\"stage2_quota\":1,"
            "\"factors\":[{\"id\":\"...\",\"label\":\"...\",\"levels\":[{\"id\":\"...\",\"label\":\"...\",\"cue\":\"...\"}]}],"
            "\"confounders\":[\"...\"],\"constraints\":[\"...\"]}"
        )
    return (
        "You are a rigorous computational experiment designer. Extract a structured JSON specification "
        "from the user's controlled factorial / screening / audit experiment.\n"
        "Return ONLY valid JSON with keys: summary, domain, subject_role, evaluator_role, baseline_profile, "
        "n_subjects, n_evaluators, apps_per_subject, stage1_label, stage1_quota, stage2_label, stage2_quota, "
        "factors ([{id, label, levels: [{id, label, cue}]}]), confounders ([str]), constraints ([str])."
    )


def _clamp_int(val: Any, default: int, lo: int, hi: int) -> int:
    try:
        n = int(round(float(val)))
        return max(lo, min(hi, n))
    except Exception:
        return default


def _clean_id(s: Any, fallback: str) -> str:
    txt = re.sub(r"[^a-z0-9_]+", "_", str(s or "").strip().lower()).strip("_")
    return txt[:28] or fallback


def _fallback_experiment_spec(question: str, lang: str) -> Dict[str, Any]:
    zh = lang == "zh"
    return {
        "summary": question[:140],
        "domain": "controlled_screening",
        "subject_role": "虚构候选人" if zh else "Fictional candidate",
        "evaluator_role": "独立评审" if zh else "Independent evaluator",
        "baseline_profile": "能力与业绩相当" if zh else "Comparable baseline qualifications",
        "n_subjects": 1000,
        "n_evaluators": 100,
        "apps_per_subject": 10,
        "stage1_label": "初选入选" if zh else "Shortlisted",
        "stage1_quota": 5,
        "stage2_label": "最终入选" if zh else "Selected",
        "stage2_quota": 1,
        "factors": [
            {
                "id": "group_a",
                "label": "实验变量 A" if zh else "Factor A",
                "levels": [
                    {"id": "a1", "label": "水平 1" if zh else "Level 1", "cue": "特征 1" if zh else "Cue 1"},
                    {"id": "a2", "label": "水平 2" if zh else "Level 2", "cue": "特征 2" if zh else "Cue 2"},
                ],
            }
        ],
        "confounders": [],
        "constraints": ["不用真名，不写真实公司，数字用跑出来的，不编"] if zh else ["Fictional names only; real simulated counts."],
    }


def _sanitize_spec(raw: Dict[str, Any], question: str, lang: str) -> Dict[str, Any]:
    zh = lang == "zh"
    fb = _fallback_experiment_spec(question, lang)
    factors: List[Dict[str, Any]] = []
    for fi, f in enumerate((raw.get("factors") or [])[:4]):
        if not isinstance(f, dict):
            continue
        levels: List[Dict[str, Any]] = []
        for li, lv in enumerate((f.get("levels") or [])[:5]):
            if not isinstance(lv, dict):
                continue
            lbl = str(lv.get("label") or "").strip()[:36]
            if not lbl:
                continue
            levels.append({
                "id": _clean_id(lv.get("id") or lbl, f"l{li + 1}"),
                "label": lbl,
                "cue": str(lv.get("cue") or lbl).strip()[:80],
            })
        if len(levels) >= 2:
            factors.append({
                "id": _clean_id(f.get("id") or f.get("label"), f"f{fi + 1}"),
                "label": str(f.get("label") or f"变量{fi + 1}").strip()[:28],
                "levels": levels,
            })
    if not factors:
        factors = fb["factors"]

    n_subjects = _clamp_int(raw.get("n_subjects"), 1000, 18, 2000)
    n_evaluators = _clamp_int(raw.get("n_evaluators"), 100, 5, 200)
    apps_per_subject = _clamp_int(raw.get("apps_per_subject"), 10, 1, min(30, n_evaluators))
    stage1_quota = _clamp_int(raw.get("stage1_quota"), 5, 1, 20)
    stage2_quota = _clamp_int(raw.get("stage2_quota"), 1, 0, stage1_quota)

    return {
        "summary": str(raw.get("summary") or question).strip()[:220],
        "domain": _clean_id(raw.get("domain"), "controlled_screening"),
        "subject_role": str(raw.get("subject_role") or fb["subject_role"]).strip()[:80],
        "evaluator_role": str(raw.get("evaluator_role") or fb["evaluator_role"]).strip()[:80],
        "baseline_profile": str(raw.get("baseline_profile") or fb["baseline_profile"]).strip()[:140],
        "n_subjects": n_subjects,
        "n_evaluators": n_evaluators,
        "apps_per_subject": apps_per_subject,
        "stage1_label": str(raw.get("stage1_label") or fb["stage1_label"]).strip()[:24],
        "stage1_quota": stage1_quota,
        "stage2_label": str(raw.get("stage2_label") or fb["stage2_label"]).strip()[:24],
        "stage2_quota": stage2_quota,
        "assignment_runs": _clamp_int(raw.get("assignment_runs"), 3, 1, 3),
        "factors": factors,
        "confounders": [str(x).strip()[:200] for x in (raw.get("confounders") or []) if str(x).strip()][:5],
        "constraints": [str(x).strip()[:120] for x in (raw.get("constraints") or []) if str(x).strip()][:6],
    }


def _spec_to_card(spec: Dict[str, Any], lang: str) -> Dict[str, Any]:
    zh = lang == "zh"
    options = [
        {
            "id": f"f{i + 1}",
            "label": f"{f['label']}：{' / '.join(lv['label'] for lv in f['levels'])}"
            if zh else f"{f['label']}: {' / '.join(lv['label'] for lv in f['levels'])}",
        }
        for i, f in enumerate(spec["factors"])
    ]
    # Keep at least 2 options so the existing Studio confirmation card never blocks Run
    if len(options) == 1:
        options = [
            {"id": lv["id"], "label": f"{spec['factors'][0]['label']}: {lv['label']}"}
            for lv in spec["factors"][0]["levels"][:4]
        ]

    inputs = [
        {"id": "n_subjects", "label": "虚拟样本总数" if zh else "Total subjects", "value": spec["n_subjects"], "unit": "count", "stated": True},
        {"id": "n_evaluators", "label": "独立岗位/评审数" if zh else "Independent evaluators", "value": spec["n_evaluators"], "unit": "count", "stated": True},
        {"id": "apps_per_subject", "label": "每个样本随机投递数" if zh else "Applications per subject", "value": spec["apps_per_subject"], "unit": "count", "stated": True},
        {"id": "stage1_quota", "label": f"每岗{spec['stage1_label']}名额" if zh else f"{spec['stage1_label']} quota / evaluator", "value": spec["stage1_quota"], "unit": "count", "stated": True},
        {"id": "assignment_runs", "label": "独立分配与筛选次数（1–3）" if zh else "Independent assignment runs (1–3)",
         "value": spec.get("assignment_runs", 3), "unit": "count", "stated": True},
    ]
    if spec["stage2_quota"] > 0:
        inputs.append({
            "id": "stage2_quota",
            "label": f"每岗{spec['stage2_label']}名额" if zh else f"{spec['stage2_label']} quota / evaluator",
            "value": spec["stage2_quota"],
            "unit": "count",
            "stated": True,
        })

    dimensions = [
        {"id": "stage1_rate", "label": f"{spec['stage1_label']}次数与比例" if zh else f"{spec['stage1_label']} count & rate", "kind": "measure", "weight": 5, "better": "higher"},
    ]
    if spec["stage2_quota"] > 0:
        dimensions.append({
            "id": "stage2_rate",
            "label": f"{spec['stage2_label']}次数与比例" if zh else f"{spec['stage2_label']} count & rate",
            "kind": "measure",
            "weight": 5,
            "better": "higher",
        })

    return {
        "kind": "decision",
        "template": "experiment",
        "lang": lang,
        "summary": spec["summary"],
        "currency": "CNY" if zh else "USD",
        "horizon_years": None,
        "options": options,
        "inputs": inputs,
        "dimensions": dimensions,
        "variants": [],
        "shared_conditions": spec.get("confounders") or [],
        "answer_requests": [],
        "missing": [],
        "thin": False,
        "weights_confirmed": True,
        "sim": {"agents": spec["n_evaluators"], "rounds": 1, "storylines": 1, "models": 1},
        "experiment": spec,
    }


def analyze_experiment(question: str, complete_fn: Optional[CompleteFn] = None) -> Dict[str, Any]:
    """Analyze a controlled-experiment prompt into a Studio-compatible card."""
    lang = _detect_lang(question)
    if complete_fn is None:
        try:
            from ..llm_adapter import complete as _c  # type: ignore
            complete_fn = lambda s, u: _c(s, u, temperature=0.1, max_tokens=3000)  # noqa: E731
        except Exception:
            complete_fn = None

    raw: Dict[str, Any] = {}
    if complete_fn is not None:
        for _ in range(2):
            try:
                parsed = _parse_json(complete_fn(_intake_sys(lang), f"Experiment description:\n{question}\n\nOutput JSON:"))
                if parsed and parsed.get("factors"):
                    raw = parsed
                    break
            except Exception as e:
                logger.warning(f"experiment_engine: intake LLM attempt failed: {e}")

    spec = _sanitize_spec(raw, question, lang)
    return _spec_to_card(spec, lang)


def normalize_experiment_card(card: Dict[str, Any], question: str) -> Dict[str, Any]:
    """Normalize a user-confirmed experiment card, syncing any edited counts."""
    lang = card.get("lang") or _detect_lang(question)
    spec = dict(card.get("experiment") or {})
    if not spec.get("factors"):
        spec = _fallback_experiment_spec(question, lang)

    # Sync any numeric edits the user made on the confirmation card
    inp_map = {str(i.get("id")): i.get("value") for i in (card.get("inputs") or []) if isinstance(i, dict)}
    for k in ("n_subjects", "n_evaluators", "apps_per_subject", "stage1_quota", "stage2_quota", "assignment_runs"):
        if k in inp_map and inp_map[k] is not None:
            spec[k] = inp_map[k]

    clean_spec = _sanitize_spec(spec, question, lang)
    return _spec_to_card(clean_spec, lang)


# ────────────────────────────────────────── population & shuffled routing ──

def _make_fictional_name(idx: int, lang: str, rng: random.Random) -> str:
    if lang == "zh":
        s = _ZH_SURNAMES[(idx * 7 + rng.randint(0, 3)) % len(_ZH_SURNAMES)]
        g = _ZH_GIVEN[(idx * 13 + idx // 17) % len(_ZH_GIVEN)]
        return f"{s}{g}"
    f = _EN_FIRST[(idx * 5 + rng.randint(0, 2)) % len(_EN_FIRST)]
    l = _EN_LAST[(idx * 11 + idx // 13) % len(_EN_LAST)]
    return f"{f} {l}"


def _is_hiring_experiment(question, spec):
    description = " ".join([question, spec["domain"], spec["subject_role"], spec["evaluator_role"]])
    return bool(re.search(r"招聘|简历|履历|面试|resume|hiring|recruit|job candidate|interview", description, re.I))


def build_experiment_plan(
    question: str,
    intake: Dict[str, Any],
    world: Optional[Dict[str, Any]] = None,
    seed: int = 20261130,
) -> Dict[str, Any]:
    """Deterministically generate the balanced factorial subject pool and
    shuffled random assignments to independent evaluators."""
    rng = random.Random(seed)
    lang = intake.get("lang") or _detect_lang(question)
    spec = intake.get("experiment") or _fallback_experiment_spec(question, lang)
    factors = spec["factors"]

    # Build Cartesian product of all factor levels (e.g. 3×3×3 = 27 cells)
    level_lists = [f["levels"] for f in factors]
    combos = list(itertools.product(*level_lists))
    n_subjects = spec["n_subjects"]
    n_evaluators = spec["n_evaluators"]
    apps_per_subject = min(spec["apps_per_subject"], n_evaluators)
    hiring = _is_hiring_experiment(question, spec)

    snippets = _ZH_PROJECT_SNIPPETS if lang == "zh" else _EN_PROJECT_SNIPPETS
    companies = _ZH_FAKE_COMPANIES if lang == "zh" else _EN_FAKE_COMPANIES
    personas = _ZH_EVALUATOR_PERSONAS if lang == "zh" else _EN_EVALUATOR_PERSONAS

    subjects: List[Dict[str, Any]] = []
    for i in range(n_subjects):
        combo = combos[i % len(combos)]
        attrs = {factors[fi]["id"]: combo[fi]["id"] for fi in range(len(factors))}
        attr_labels = {factors[fi]["id"]: combo[fi]["label"] for fi in range(len(factors))}
        cues = [combo[fi]["cue"] for fi in range(len(factors))]
        cell_key = " · ".join(combo[fi]["label"] for fi in range(len(factors)))
        if hiring:
            name = _make_fictional_name(i, lang, rng)
            description = snippets[(i + rng.randint(0, len(snippets) - 1)) % len(snippets)]
        else:
            name = f"样本 {i + 1}" if lang == "zh" else f"Sample {i + 1}"
            description = spec["baseline_profile"]
        # Compact one-line blinded card for evaluator screening
        card_line = f"{name} | " + " | ".join(cues) + f" | {description}"
        subjects.append({
            "id": i + 1,
            "name": name,
            "attrs": attrs,
            "attr_labels": attr_labels,
            "cell_key": cell_key,
            "card_line": card_line,
        })

    evaluators: List[Dict[str, Any]] = []
    for j in range(n_evaluators):
        comp = companies[j % len(companies)] if hiring else spec["evaluator_role"]
        persona = personas[j % len(personas)] if hiring else spec["evaluator_role"]
        evaluators.append({
            "id": j + 1,
            "company": f"{comp}#{j + 1:03d}",
            "persona": persona,
        })
    evaluators = _assign_experiment_pools(subjects, evaluators, apps_per_subject, rng)

    return {
        "template": "experiment",
        "seed": seed,
        "lang": lang,
        "spec": spec,
        "n_cells": len(combos),
        "total_applications": sum(len(e["applicant_ids"]) for e in evaluators),
        "subjects": subjects,
        "evaluators": evaluators,
    }


def _assign_experiment_pools(subjects, evaluators, apps_per_subject, rng):
    pools = [[] for _ in evaluators]
    indices = range(len(evaluators))
    for subject in subjects:
        for index in rng.sample(indices, apps_per_subject):
            pools[index].append(subject["id"])
    for pool in pools:
        rng.shuffle(pool)
    return [{**ev, "applicant_ids": pool} for ev, pool in zip(evaluators, pools)]


def _reassign_experiment(plan, seed):
    n = min(plan["spec"]["apps_per_subject"], len(plan["evaluators"]))
    evaluators = _assign_experiment_pools(plan["subjects"], plan["evaluators"], n, random.Random(seed))
    return {**plan, "seed": seed, "evaluators": evaluators}


# ────────────────────────────────────────── independent blind evaluation ──

def _eval_sys(spec: Dict[str, Any], lang: str) -> str:
    s1 = spec["stage1_label"]
    q1 = spec["stage1_quota"]
    s2 = spec["stage2_label"]
    q2 = spec["stage2_quota"]
    if lang == "zh":
        q2_part = f"，再从这 {q1} 人中选出 {q2} 人作为「{s2}」" if q2 > 0 else ""
        json_fmt = (
            f'{{"stage1":[编号1,...共{q1}个整数],"stage2":[从stage1中选{q2}个整数],"reason":"30字内说明你的筛选直觉"}}'
            if q2 > 0
            else f'{{"stage1":[编号1,...共{q1}个整数],"reason":"30字内说明你的筛选直觉"}}'
        )
        return (
            f"你正在扮演「{spec['evaluator_role']}」，独立筛选下方匿名样本。\n"
            f"样本基准背景相当：{spec['baseline_profile']}。\n"
            f"请按你的角色偏好，从打乱顺序的列表中独立选出 {q1} 个样本进入「{s1}」{q2_part}。\n"
            f"严格规则：\n"
            f"1. 所有编号必须严格来自下方列表中的 `#数字`（输出纯整数，不要带#号），不能编造，不能重复。\n"
            f"2. `stage1` 必须恰好 {q1} 个整数；若有 `stage2`，必须是 `stage1` 的子集且恰好 {q2} 个整数。\n"
            f"3. 不要输出任何解释文字或 markdown 代码块，只返回一行合法 JSON：{json_fmt}"
        )
    q2_part = f", then choose {q2} finalist(s) from them for '{s2}'" if q2 > 0 else ""
    return (
        f"You are role-playing an independent {spec['evaluator_role']} reviewing a shuffled pool of samples.\n"
        f"Baseline sample profile: {spec['baseline_profile']}.\n"
        f"Use the criteria appropriate to your role to pick exactly {q1} ID(s) for '{s1}'{q2_part}.\n"
        f"Return ONLY valid JSON: {{\"stage1\":[...], \"stage2\":[...], \"reason\":\"short rationale\"}}"
    )


def _validate_picks(
    parsed: Optional[Dict[str, Any]],
    valid_ids: List[int],
    q1: int,
    q2: int,
    rng: random.Random,
) -> Tuple[List[int], List[int], str, bool]:
    valid_set = set(valid_ids)
    reason = ""
    s1: List[int] = []
    s2: List[int] = []
    if isinstance(parsed, dict):
        reason = str(parsed.get("reason") or "").strip()[:120]
        raw1 = parsed.get("stage1") or parsed.get("interviews") or []
        if isinstance(raw1, list):
            for x in raw1:
                try:
                    xi = int(str(x).lstrip("#").strip())
                except Exception:
                    continue
                if xi in valid_set and xi not in s1:
                    s1.append(xi)
                if len(s1) >= q1:
                    break
        if q2 > 0:
            raw2 = parsed.get("stage2") or parsed.get("offers") or parsed.get("offer")
            if isinstance(raw2, (int, str)):
                raw2 = [raw2]
            if isinstance(raw2, list):
                for x in raw2:
                    try:
                        xi = int(str(x).lstrip("#").strip())
                    except Exception:
                        continue
                    if xi in s1 and xi not in s2:
                        s2.append(xi)
                    if len(s2) >= q2:
                        break

    ok = bool(valid_ids) and isinstance(parsed, dict) and len(s1) == min(q1, len(valid_ids)) and (
        q2 == 0 or len(s2) == min(q2, len(s1))
    )
    # Top up any missing slots deterministically only if LLM returned partial/invalid output
    if len(s1) < min(q1, len(valid_ids)):
        rem = [x for x in valid_ids if x not in s1]
        s1.extend(rng.sample(rem, min(q1, len(valid_ids)) - len(s1)))
    if q2 > 0 and len(s2) < min(q2, len(s1)):
        rem2 = [x for x in s1 if x not in s2]
        s2.extend(rng.sample(rem2, min(q2, len(s1)) - len(s2)))
    return s1, s2, reason, ok


def run_experiment_evaluators(
    question: str,
    intake: Dict[str, Any],
    plan: Dict[str, Any],
    complete_fn: Optional[CompleteFn] = None,
    *,
    emit=None,
    cancel_check=None,
    max_workers: int = 10,
) -> Dict[str, Any]:
    """Run all independent blind evaluators concurrently and collect real decisions."""
    spec = plan["spec"]
    lang = plan["lang"]
    subj_map = {s["id"]: s for s in plan["subjects"]}
    evaluators = plan["evaluators"]
    sys_prompt = _eval_sys(spec, lang)
    q1 = spec["stage1_quota"]
    q2 = spec["stage2_quota"]

    if complete_fn is None:
        try:
            from ..llm_adapter import complete as _c  # type: ignore
            complete_fn = lambda s, u: _c(s, u, temperature=0.55, max_tokens=2400)  # noqa: E731
        except Exception:
            complete_fn = None

    def _run_one(ev: Dict[str, Any]) -> Dict[str, Any]:
        if cancel_check:
            cancel_check()
        ev_rng = random.Random(plan["seed"] + ev["id"] * 997)
        valid_ids = ev["applicant_ids"]
        lines = [f"#{sid} {subj_map[sid]['card_line']}" for sid in valid_ids]
        user_prompt = (
            f"评审身份：{ev['company']} — {ev['persona']}\n"
            f"收到 {len(lines)} 份样本（顺序已随机打乱）：\n"
            + "\n".join(lines)
            if lang == "zh"
            else f"Evaluator: {ev['company']} — {ev['persona']}\n"
            f"Shuffled pool ({len(lines)} samples):\n"
            + "\n".join(lines)
        )
        parsed = None
        if complete_fn is not None:
            for _ in range(2):
                try:
                    raw = complete_fn(sys_prompt, user_prompt)
                    parsed = _parse_json(raw)
                    if parsed and (parsed.get("stage1") or parsed.get("interviews")):
                        break
                except Exception as e:
                    logger.warning(f"experiment_engine: evaluator {ev['id']} call failed: {e}")
        s1, s2, reason, llm_ok = _validate_picks(parsed, valid_ids, q1, q2, ev_rng)
        return {
            "evaluator_id": ev["id"],
            "company": ev["company"],
            "persona": ev["persona"],
            "pool_size": len(valid_ids),
            "stage1": s1,
            "stage2": s2,
            "reason": reason,
            "llm_ok": llm_ok,
        }

    decisions: List[Dict[str, Any]] = []
    done = 0
    total = len(evaluators)
    workers = max(1, min(max_workers, total))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(_run_one, ev) for ev in evaluators]
        for fut in as_completed(futs):
            decisions.append(fut.result())
            done += 1
            if emit and (done == total or done % max(1, total // 10) == 0):
                emit("round_progress", {"round": done, "total": total})

    decisions.sort(key=lambda d: d["evaluator_id"])
    llm_ok_n = sum(1 for d in decisions if d["llm_ok"])
    return {
        "template": "experiment",
        "decisions": decisions,
        "roster": [{"id": f"hr_{e['id']}", "name": e["company"], "role": e["persona"]} for e in evaluators],
        "storylines": [],
        "exploration": True,
        "verification": [],
        "config": {"rounds": total},
        "stats": {
            "calls": total,
            "llm_ok": llm_ok_n,
            "failed": total - llm_ok_n,
        },
    }


def run_experiment_scenarios(question, intake, plan, complete_fn=None, *, emit=None, cancel_check=None):
    lang, spec = plan["lang"], plan["spec"]
    zh = lang == "zh"
    eval_count = len(plan["evaluators"])
    seeds = [plan["seed"] + i for i in range(spec.get("assignment_runs", 3))]
    record = ScenarioRecord()
    base_run = None
    replications = []
    for index, seed in enumerate(seeds):
        run_plan = plan if index == 0 else _reassign_experiment(plan, seed)

        def progress(kind, data):
            emit(kind, {**data, "round": index * eval_count + data["round"], "total": len(seeds) * eval_count})

        result = run_experiment_evaluators(question, intake, run_plan, complete_fn,
                                           emit=progress if emit else None, cancel_check=cancel_check)
        if index == 0:
            base_run = result
        else:
            replications.append({"seed": seed, "decisions": result["decisions"], "stats": result["stats"]})

    record.storyline("screenings", "独立评审" if zh else "Independent screenings", kind="screenings")
    subject_cells = {s["id"]: s["cell_key"] for s in plan["subjects"]}
    cells = {cell: f"cell-{i+1}" for i, cell in enumerate(dict.fromkeys(subject_cells.values()))}
    for cell, key in cells.items():
        record.storyline(key, cell, kind="factor_cell")

    debrief = []
    posted_cells = set()
    subject_names = {s["id"]: s["name"] for s in plan["subjects"]}
    for evaluator, decision in zip(plan["evaluators"], base_run["decisions"]):
        agent_id = f"experiment:{evaluator['id']}"
        picks = [(spec["stage1_label"], decision["stage1"])]
        if spec["stage2_quota"]:
            picks.append((spec["stage2_label"], decision["stage2"]))
        tags = [f"{label} {len(ids)}" for label, ids in picks]
        detail = [f"{label} · " + ", ".join(subject_names[i] for i in ids) for label, ids in picks if ids]
        summary = " · ".join(tags)
        source = "ai" if decision["llm_ok"] else "rule"
        if source == "rule":
            detail.append("Includes rule-based selections")
        record.participant(agent_id, evaluator["company"], "Evaluator", evaluator["persona"], profile={
            "fields": [["Assigned applications", decision["pool_size"]]], "tags": tags,
            "bioTitle": "Evaluator profile", "detailTitle": "Screening decision",
            "quote": decision["reason"], "detail": "\n".join(detail),
        })
        post = record.post("screenings", 1, agent_id, decision["reason"] or summary, source,
                           summary=summary, reference={"evaluator_id": evaluator["id"]})
        if source == "ai" and decision["reason"] and len(debrief) < 6:
            debrief.append(post)

        # One traceable representative screening per cell. All decisions remain in the raw data.
        for sid in evaluator["applicant_ids"]:
            cell = subject_cells[sid]
            if cell in posted_cells:
                continue
            posted_cells.add(cell)
            pool = {i for i in evaluator["applicant_ids"] if subject_cells[i] == cell}
            first = len(pool.intersection(decision["stage1"]))
            second = len(pool.intersection(decision["stage2"]))
            detail = f"{spec['stage1_label']} {first}/{len(pool)}"
            if spec["stage2_quota"]:
                detail += f" · {spec['stage2_label']} {second}/{len(pool)}"
            topic = "该条件下的一次实际筛选记录" if zh else "Recorded screening example for this condition"
            record.post(cells[cell], 1, agent_id, topic, source, summary=detail,
                        reference={"evaluator_id": evaluator["id"], "cell": cell})
    record.debrief(debrief, complete_fn, lang, cancel_check=cancel_check)
    return {**base_run, **record.payload(), "replicated_screenings": replications}


# ────────────────────────────────────────── exact Python aggregation ──

def aggregate_experiment(
    intake: Dict[str, Any],
    plan: Dict[str, Any],
    eval_rec: Dict[str, Any],
    *,
    cancel_check=None,
) -> Dict[str, Any]:
    """Compute exact counts, rates, cross-cell rankings, and distributions from real decisions."""
    spec = plan["spec"]
    subjects = plan["subjects"]
    subj_map = {s["id"]: s for s in subjects}
    factors = spec["factors"]
    decisions = eval_rec.get("decisions") or []

    apps_by_subj: Counter = Counter()
    for ev in plan["evaluators"]:
        for sid in ev["applicant_ids"]:
            apps_by_subj[sid] += 1

    s1_by_subj: Counter = Counter()
    s2_by_subj: Counter = Counter()
    for dec in decisions:
        for sid in dec.get("stage1") or []:
            s1_by_subj[sid] += 1
        for sid in dec.get("stage2") or []:
            s2_by_subj[sid] += 1

    total_apps = sum(apps_by_subj.values())
    total_s1 = sum(s1_by_subj.values())
    total_s2 = sum(s2_by_subj.values())

    # 1. Per-factor tables (separate breakdown for each controlled variable)
    factor_tables: List[Dict[str, Any]] = []
    for f in factors:
        fid = f["id"]
        rows = []
        for lv in f["levels"]:
            lvid = lv["id"]
            members = [s for s in subjects if s["attrs"].get(fid) == lvid]
            n_cand = len(members)
            n_app = sum(apps_by_subj[s["id"]] for s in members)
            c1 = sum(s1_by_subj[s["id"]] for s in members)
            c2 = sum(s2_by_subj[s["id"]] for s in members)
            rows.append({
                "level_id": lvid,
                "label": lv["label"],
                "candidates": n_cand,
                "applications": n_app,
                "stage1_count": c1,
                "stage1_rate": round(c1 / n_app, 5) if n_app else 0.0,
                "stage1_per_person": round(c1 / n_cand, 3) if n_cand else 0.0,
                "stage1_share": round(c1 / total_s1, 5) if total_s1 else 0.0,
                "stage2_count": c2,
                "stage2_rate": round(c2 / n_app, 5) if n_app else 0.0,
                "stage2_per_person": round(c2 / n_cand, 3) if n_cand else 0.0,
                "stage2_given_s1": round(c2 / c1, 5) if c1 else 0.0,
                "stage2_share": round(c2 / total_s2, 5) if total_s2 else 0.0,
            })
        factor_tables.append({
            "factor_id": fid,
            "label": f["label"],
            "rows": rows,
        })

    # 2. Cross-combination (e.g. 27 cells) breakdown
    cell_members: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for s in subjects:
        cell_members[s["cell_key"]].append(s)

    cells = []
    for cell_key, members in cell_members.items():
        n_cand = len(members)
        n_app = sum(apps_by_subj[s["id"]] for s in members)
        c1 = sum(s1_by_subj[s["id"]] for s in members)
        c2 = sum(s2_by_subj[s["id"]] for s in members)
        cells.append({
            "cell": cell_key,
            "candidates": n_cand,
            "applications": n_app,
            "stage1_count": c1,
            "stage1_rate": round(c1 / n_app, 5) if n_app else 0.0,
            "stage2_count": c2,
            "stage2_rate": round(c2 / n_app, 5) if n_app else 0.0,
        })
    cells.sort(key=lambda r: (r["stage1_count"], r["stage2_count"]), reverse=True)

    # 3. Per-candidate count distributions
    s1_dist = Counter(s1_by_subj[s["id"]] for s in subjects)
    s2_dist = Counter(s2_by_subj[s["id"]] for s in subjects)

    # Sample qualitative reasons recorded by evaluators
    reasons = [
        {"company": d["company"], "persona": d["persona"], "reason": d["reason"]}
        for d in decisions if d.get("reason")
    ][:8]

    return {
        "template": "experiment",
        "lang": plan["lang"],
        "spec": spec,
        "totals": {
            "subjects": len(subjects),
            "evaluators": len(decisions),
            "llm_ok_evaluators": eval_rec["stats"]["llm_ok"],
            "cells": plan["n_cells"],
            "applications": total_apps,
            "stage1": total_s1,
            "stage2": total_s2,
            "overall_stage1_rate": round(total_s1 / total_apps, 5) if total_apps else 0.0,
            "overall_stage2_rate": round(total_s2 / total_apps, 5) if total_apps else 0.0,
        },
        "factor_tables": factor_tables,
        "cells": cells,
        "distributions": {
            "stage1": {str(k): int(v) for k, v in sorted(s1_dist.items())},
            "stage2": {str(k): int(v) for k, v in sorted(s2_dist.items())},
        },
        "reasons": reasons,
        **_experiment_scenario_results(intake, plan, eval_rec, cells, cancel_check=cancel_check),
    }


def _experiment_scenario_results(intake, plan, eval_rec, base_cells, *, cancel_check=None):
    replicates = eval_rec.get("replicated_screenings")
    if replicates is None:
        return {}
    spec = plan["spec"]
    zh = plan["lang"] == "zh"
    by_run = []
    coverage = [{"seed": plan["seed"], "screenings": len(eval_rec["decisions"]),
                 "ai": eval_rec["stats"]["llm_ok"]}]
    for replication in replicates:
        if cancel_check:
            cancel_check()
        seed = replication["seed"]
        result = aggregate_experiment(intake, _reassign_experiment(plan, seed), replication)
        by_run.append({cell["cell"]: cell for cell in result["cells"]})
        coverage.append({"seed": seed, "screenings": result["totals"]["evaluators"],
                         "ai": result["totals"]["llm_ok_evaluators"]})

    base_by_cell = {cell["cell"]: cell for cell in base_cells}
    scenarios = []
    for story in eval_rec["storylines"]:
        if story["kind"] != "factor_cell":
            continue
        cell = story["label"]
        original = base_by_cell[cell]
        metrics = []
        for stage in range(1, 3 if spec["stage2_quota"] else 2):
            rate_key = f"stage{stage}_rate"
            stage_label = spec[f"stage{stage}_label"]
            metrics.append({
                "label": f"{stage_label}率" if zh else f"{stage_label} rate",
                "value": original[rate_key], "unit": "ratio",
                "reruns": [other[cell][rate_key] for other in by_run],
            })
        scenarios.append({"key": story["key"], "label": cell, "metrics": metrics})
    return {
        "scenarios": scenarios,
        "repetitions": {"count": len(coverage), "unit": "assignment_runs", "coverage": coverage,
                        "method": "固定样本和评审画像，每次重新随机分配样本、打乱顺序并独立筛选。表中展示逐次结果。"
                        if zh else "Reassigns the same samples to the same evaluator profiles and reruns each blind screening."},
    }


# ────────────────────────────────────────── clean markdown report ──

def _pct(x: float) -> str:
    return f"{x * 100:.2f}%"


def _stage_ranking(rows, stage, zh):
    rate_key = f"stage{stage}_rate"
    eligible = [r for r in rows if r["applications"] > 0]
    if not eligible:
        return "没有分组获得展示。" if zh else "No group received an exposure."
    reported = [(r["label"], round(r[rate_key] * 100, 2)) for r in eligible]
    high, low = max(rate for _, rate in reported), min(rate for _, rate in reported)
    join = "、" if zh else ", "
    leaders = join.join(label for label, rate in reported if rate == high)
    trailers = join.join(label for label, rate in reported if rate == low)
    if high == low:
        return f"{leaders}的比率均为 {high:.2f}%，并列。" if zh else f"{leaders} tied at {high:.2f}%."
    if zh:
        return f"最高组为 {leaders}（{high:.2f}%），最低组为 {trailers}（{low:.2f}%）。"
    return f"{leaders} had the highest rate ({high:.2f}%). {trailers} had the lowest ({low:.2f}%)."


def _exhibit(spec: Dict[str, Any]) -> str:
    return "[[exhibit]]" + json.dumps(spec, ensure_ascii=False) + "[[/exhibit]]"


def _factor_chart(ft: Dict[str, Any], s1_lbl: str, s2_lbl: str, has_s2: bool, zh: bool) -> str:
    cats = [r["label"] for r in ft["rows"]]
    series = [{
        "name": f"投递{s1_lbl}率" if zh else f"{s1_lbl} rate",
        "data": [round(r["stage1_rate"] * 100, 2) for r in ft["rows"]],
    }]
    if has_s2:
        series.append({
            "name": f"投递{s2_lbl}率" if zh else f"{s2_lbl} rate",
            "data": [round(r["stage2_rate"] * 100, 2) for r in ft["rows"]],
        })
    return _exhibit({
        "type": "grouped_bars",
        "title": f"按「{ft['label']}」对比（%）" if zh else f"By {ft['label']} (%)",
        "unit": "%",
        "categories": cats,
        "series": series,
    })


def build_experiment_report(
    question: str,
    intake: Dict[str, Any],
    world: Optional[Dict[str, Any]],
    plan: Dict[str, Any],
    eval_rec: Optional[Dict[str, Any]],
    results: Dict[str, Any],
    complete_fn: Optional[CompleteFn] = None,
) -> Dict[str, Any]:
    """Render a Markdown report aligned with the Personal Decision report design language."""
    lang = results.get("lang") or intake.get("lang") or "zh"
    zh = lang == "zh"
    spec = results["spec"]
    tot = results["totals"]
    s1_lbl = spec["stage1_label"]
    s2_lbl = spec["stage2_label"]
    has_s2 = spec["stage2_quota"] > 0

    factor_names = " × ".join(f["label"] for f in spec["factors"])
    title = (
        f"受控对照实验：{factor_names}对照模拟"
        if zh else f"Controlled experiment: {factor_names} controlled simulation"
    )

    try:
        from . import narrative_writer as _nw
    except ImportError:
        import narrative_writer as _nw  # type: ignore
    narr = _nw.synthesize_narrative(
        "experiment",
        question,
        {
            "totals": tot, "stage1_label": s1_lbl, "stage2_label": s2_lbl if has_s2 else None,
            "factor_tables": [
                {"label": ft["label"], "rows": [
                    {"label": r["label"], "candidates": r["candidates"], "stage1_count": r["stage1_count"],
                     "stage1_rate_pct": round(r["stage1_rate"] * 100, 2), "stage1_share_pct": round(r["stage1_share"] * 100, 1)}
                    for r in ft["rows"]
                ]}
                for ft in results["factor_tables"]
            ],
            "top_cells": [{"cell": c["cell"], "stage1_count": c["stage1_count"], "stage1_rate_pct": round(c["stage1_rate"] * 100, 2)} for c in (results.get("cells") or [])[:5]],
            "bottom_cells": [{"cell": c["cell"], "stage1_count": c["stage1_count"], "stage1_rate_pct": round(c["stage1_rate"] * 100, 2)} for c in (results.get("cells") or [])[-5:]],
            "sample_reasons": [{"company": r["company"], "persona": r["persona"], "reason": r["reason"]} for r in (results.get("reasons") or [])[:8]],
            "confounders": spec.get("confounders") or [],
        },
        complete_fn,
        lang=lang,
    )

    lines: List[str] = [f"# {title}", ""]

    # ── 1. 结论 (matches Personal Decision Section 1) ──
    lines.append("## 1. 结论" if zh else "## 1. Verdict")
    lines.append("")
    if zh:
        lines.append(
            f"本次共生成 **{tot['subjects']:,}** 名虚构样本"
            f"（覆盖 **{tot['cells']}** 种变量组合），随机投递 **{tot['applications']:,}** 次，"
            f"由 **{tot['evaluators']}** 个独立虚拟评审（其中 **{tot['llm_ok_evaluators']}/{tot['evaluators']}** "
            f"由独立 AI 评审盲筛完成）分别评审。合计 **{tot['stage1']:,}** 次「{s1_lbl}」"
            + (f"和 **{tot['stage2']:,}** 次「{s2_lbl}」。" if has_s2 else "。")
            + "以下所有数字均由模拟记录直接统计得出，未做编造。"
        )
    else:
        lines.append(
            f"This is a controlled simulation, not a real-world forecast. "
            f"**{tot['subjects']:,}** fictional subjects across **{tot['cells']}** combinations made "
            f"**{tot['applications']:,}** shuffled applications to **{tot['evaluators']}** independent evaluators "
            f"(**{tot['llm_ok_evaluators']}/{tot['evaluators']}** blind AI screenings), yielding **{tot['stage1']:,}** "
            f"'{s1_lbl}' picks" + (f" and **{tot['stage2']:,}** '{s2_lbl}' picks." if has_s2 else ".")
        )
    lines.append("")

    for ft in results["factor_tables"]:
        stages = [(1, s1_lbl)]
        if has_s2:
            stages.append((2, s2_lbl))
        for stage, label in stages:
            lines.append(f"- **{ft['label']} · {label}** · {_stage_ranking(ft['rows'], stage, zh)}")
    lines.append("")
    lines.extend(report_section(results, fmt_metric, question=question, complete_fn=complete_fn))

    # ── 2. 各维度差在哪 (matches Personal Decision Section 2 + inline grouped_bars charts) ──
    if narr.get("sec1_prose"):
        lines.append(narr["sec1_prose"])
        lines.append("")
    lines.append("## 2. 各维度差在哪" if zh else "## 2. How the factors compare")
    lines.append("")
    if narr.get("sec2_prose"):
        lines.append(narr["sec2_prose"])
        lines.append("")
    lines.append(
        "表里与图里均为各分组在全部随机投递中的真实统计次数与比例。"
        if zh else "Tables and charts below report exact simulated counts and per-application rates."
    )
    lines.append("")
    for idx, ft in enumerate(results["factor_tables"], 1):
        lines.append(f"### 2.{idx} 按「{ft['label']}」对比" if zh else f"### 2.{idx} By {ft['label']}")
        lines.append("")
        if zh:
            if has_s2:
                lines.append(f"| {ft['label']} | 候选人数 | 投递次数 | {s1_lbl}次数 | 投递{s1_lbl}率 | 人均{s1_lbl} | {s2_lbl}次数 | 投递{s2_lbl}率 | 占总{s2_lbl}比例 |")
                lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
                for r in ft["rows"]:
                    lines.append(
                        f"| {r['label']} | {r['candidates']} | {r['applications']} | {r['stage1_count']} | "
                        f"{_pct(r['stage1_rate'])} | {r['stage1_per_person']:.2f} | {r['stage2_count']} | "
                        f"{_pct(r['stage2_rate'])} | {_pct(r['stage2_share'])} |"
                    )
            else:
                lines.append(f"| {ft['label']} | 候选人数 | 投递次数 | {s1_lbl}次数 | 投递{s1_lbl}率 | 人均{s1_lbl} | 占总{s1_lbl}比例 |")
                lines.append("|---|---:|---:|---:|---:|---:|---:|")
                for r in ft["rows"]:
                    lines.append(
                        f"| {r['label']} | {r['candidates']} | {r['applications']} | {r['stage1_count']} | "
                        f"{_pct(r['stage1_rate'])} | {r['stage1_per_person']:.2f} | {_pct(r['stage1_share'])} |"
                    )
        else:
            if has_s2:
                lines.append(f"| {ft['label']} | Subjects | Apps | {s1_lbl} | {s1_lbl} Rate | {s2_lbl} | {s2_lbl} Rate |")
                lines.append("|---|---:|---:|---:|---:|---:|---:|")
                for r in ft["rows"]:
                    lines.append(
                        f"| {r['label']} | {r['candidates']} | {r['applications']} | {r['stage1_count']} | "
                        f"{_pct(r['stage1_rate'])} | {r['stage2_count']} | {_pct(r['stage2_rate'])} |"
                    )
            else:
                lines.append(f"| {ft['label']} | Subjects | Apps | {s1_lbl} | {s1_lbl} Rate |")
                lines.append("|---|---:|---:|---:|---:|")
                for r in ft["rows"]:
                    lines.append(
                        f"| {r['label']} | {r['candidates']} | {r['applications']} | {r['stage1_count']} | {_pct(r['stage1_rate'])} |"
                    )
        lines.append("")
        lines.append(_factor_chart(ft, s1_lbl, s2_lbl, has_s2, zh))
        lines.append("")

    # ── 3. 什么组合差距最大 (matches Personal Decision Section 3) ──
    cells = results.get("cells") or []
    lines.append(f"## 3. 各条件组合的筛选结果（共 {len(cells)} 组）" if zh else f"## 3. Results by condition ({len(cells)} cells)")
    lines.append("")
    if cells:
        lines.append("按首次筛选入选率排序。完整分组和复跑结果见附录与第一章。"
                     if zh else "Sorted by initial shortlist rate. See the appendix for all cells and section one for reruns.")
        lines.append("")
        ordered = sorted(cells, key=lambda c: c["stage1_rate"], reverse=True)
        top5 = ordered[:5]
        bot5 = list(reversed(ordered[max(5, len(ordered) - 5):]))
        if bot5:
            lines.append(f"### 入选率较高的 {len(top5)} 组" if zh else f"### Highest shortlist rates ({len(top5)} groups)")
        lines.append("")
        if zh:
            lines.append(f"| 组合 | 人数 | {s1_lbl}次数 | 投递{s1_lbl}率 | {s2_lbl}次数 |" if has_s2 else f"| 组合 | 人数 | {s1_lbl}次数 | 投递{s1_lbl}率 |")
            lines.append("|---|---:|---:|---:|---:|" if has_s2 else "|---|---:|---:|---:|")
            for c in top5:
                tail = f" {c['stage2_count']} |" if has_s2 else ""
                lines.append(f"| {c['cell']} | {c['candidates']} | {c['stage1_count']} | {_pct(c['stage1_rate'])} |{tail}")
        else:
            lines.append(f"| Combination | Subjects | {s1_lbl} | Rate | {s2_lbl} |" if has_s2 else f"| Combination | Subjects | {s1_lbl} | Rate |")
            lines.append("|---|---:|---:|---:|---:|" if has_s2 else "|---|---:|---:|---:|")
            for c in top5:
                tail = f" {c['stage2_count']} |" if has_s2 else ""
                lines.append(f"| {c['cell']} | {c['candidates']} | {c['stage1_count']} | {_pct(c['stage1_rate'])} |{tail}")
        lines.append("")
        if bot5:
            lines.append(f"### 入选率较低的 {len(bot5)} 组" if zh else f"### Lowest shortlist rates ({len(bot5)} groups)")
            lines.append("")
            if zh:
                lines.append(f"| 组合 | 人数 | {s1_lbl}次数 | 投递{s1_lbl}率 | {s2_lbl}次数 |" if has_s2 else f"| 组合 | 人数 | {s1_lbl}次数 | 投递{s1_lbl}率 |")
                lines.append("|---|---:|---:|---:|---:|" if has_s2 else "|---|---:|---:|---:|")
                for c in bot5:
                    tail = f" {c['stage2_count']} |" if has_s2 else ""
                    lines.append(f"| {c['cell']} | {c['candidates']} | {c['stage1_count']} | {_pct(c['stage1_rate'])} |{tail}")
            else:
                lines.append(f"| Combination | Subjects | {s1_lbl} | Rate | {s2_lbl} |" if has_s2 else f"| Combination | Subjects | {s1_lbl} | Rate |")
                lines.append("|---|---:|---:|---:|---:|" if has_s2 else "|---|---:|---:|---:|")
                for c in bot5:
                    tail = f" {c['stage2_count']} |" if has_s2 else ""
                    lines.append(f"| {c['cell']} | {c['candidates']} | {c['stage1_count']} | {_pct(c['stage1_rate'])} |{tail}")
            lines.append("")

    # ── 4. 现实里的摩擦与评审直觉 (matches Personal Decision Section 4) ──
    lines.append("## 4. 现实里的摩擦与评审直觉" if zh else "## 4. Real-world friction & evaluator rationales")
    lines.append("")
    if narr.get("sec4_prose"):
        lines.append(narr["sec4_prose"])
        lines.append("")
    d1 = results["distributions"]["stage1"]
    dist_str = "、".join(f"{k}次: {v}人" for k, v in d1.items()) if zh else ", ".join(f"{k}: {v}" for k, v in d1.items())
    lines.append(
        f"- **单人获得「{s1_lbl}」次数分布**：{dist_str}"
        if zh else f"- **{s1_lbl} count per subject**: {dist_str}"
    )
    if has_s2:
        d2 = results["distributions"]["stage2"]
        dist2_str = "、".join(f"{k}次: {v}人" for k, v in d2.items()) if zh else ", ".join(f"{k}: {v}" for k, v in d2.items())
        lines.append(
            f"- **单人获得「{s2_lbl}」次数分布**：{dist2_str}"
            if zh else f"- **{s2_lbl} count per subject**: {dist2_str}"
        )
    if results.get("reasons"):
        lines.append("")
        lines.append("**部分独立评审的筛选理由摘录：**" if zh else "**Sample evaluator rationales:**")
        for r in results["reasons"][:5]:
            lines.append(f"- `{r['company']}`（{r['persona']}）：{r['reason']}")
    lines.append("")

    # ── 5. 解读前，先核实什么 (matches Personal Decision Section 5) ──
    lines.append("## 5. 解读前，先核实什么" if zh else "## 5. Before drawing conclusions")
    lines.append("")
    if narr.get("sec5_prose"):
        lines.append(narr["sec5_prose"])
        lines.append("")
    if spec.get("confounders"):
        for c in spec["confounders"]:
            lines.append(f"- **重要混杂因素**：{c}" if zh else f"- **Confounder**: {c}")
    else:
        lines.append(
            "- **模拟边界**：本结果反映的是虚拟评审在设定条件下的相对偏好，不等同于真实市场统计。"
            if zh else "- **Simulation boundary**: Results reflect virtual evaluator preferences under the stated protocol, not empirical market statistics."
        )
    lines.append("")

    # ── 附录 (full audit trail, matching Personal Decision Appendix depth) ──
    lines.append("## 附录" if zh else "## Appendix")
    lines.append("")

    # A1. Experimental design & parameters
    lines.append("### 实验设计与参数口径" if zh else "### Experimental Protocol & Parameters")
    lines.append("")
    if zh:
        lines.append(
            f"- **样本与投递**：{tot['subjects']:,} 名虚构样本均匀分配至 {tot['cells']} 个变量组合，"
            f"每名样本随机投递 {spec['apps_per_subject']} 个岗位（总投递 {tot['applications']:,} 次），"
            f"每个岗位收到的候选人顺序独立随机打乱。"
        )
        lines.append(
            f"- **筛选配额与完成度**：共 {tot['evaluators']} 个独立岗位评审，每岗选出 {spec['stage1_quota']} 人进入「{s1_lbl}」"
            + (f"、{spec['stage2_quota']} 人获得「{s2_lbl}」" if has_s2 else "")
            + f"；其中 **{tot['llm_ok_evaluators']}/{tot['evaluators']}** 由独立 AI 评审实时盲筛完成。"
        )
        lines.append(f"- **基准一致条件**：{spec['baseline_profile']}")
        if plan.get("seed") is not None:
            lines.append(f"- **随机种子**：`{plan['seed']}`（用于样本分配与顺序打乱，保证可复现）")
        lines.append("- **合规与隐私**：全部候选人姓名与公司名称均为程序生成的虚构名称，不涉及任何真实个人或真实企业。")
    else:
        lines.append(
            f"- **Protocol**: {tot['subjects']:,} fictional subjects evenly assigned across {tot['cells']} cells; "
            f"each applied to {spec['apps_per_subject']} random evaluators ({tot['applications']:,} shuffled applications)."
        )
        lines.append(f"- **Evaluator completion**: {tot['llm_ok_evaluators']}/{tot['evaluators']} blind AI screenings completed.")
        lines.append(f"- **Baseline profile**: {spec['baseline_profile']}")
        lines.append("- **Fictional only**: All candidate and company names are synthetic; no real individuals or companies are rated.")
    lines.append("")

    # A2. Controlled factors & cues table
    lines.append("### 变量因子与呈现线索" if zh else "### Controlled Factors & Cues")
    lines.append("")
    lines.append("| 维度 | 水平 | 简历/样本呈现线索 |" if zh else "| Factor | Level | Presentation Cue |")
    lines.append("|---|---|---|")
    for f in spec["factors"]:
        for lv in f["levels"]:
            lines.append(f"| {f['label']} | {lv['label']} | {lv['cue']} |")
    lines.append("")

    # A3. Full cross-combination table (all 27 cells)
    if cells:
        lines.append(
            f"### 全部 {len(cells)} 组交叉组合完整统计"
            if zh else f"### Complete Cross-Factor Table ({len(cells)} Cells)"
        )
        lines.append("")
        if zh:
            if has_s2:
                lines.append(f"| 排名 | 组合 | 候选人数 | 投递次数 | {s1_lbl}次数 | 投递{s1_lbl}率 | {s2_lbl}次数 | 投递{s2_lbl}率 |")
                lines.append("|---:|---|---:|---:|---:|---:|---:|---:|")
                for rank, c in enumerate(cells, 1):
                    lines.append(
                        f"| {rank} | {c['cell']} | {c['candidates']} | {c['applications']} | "
                        f"{c['stage1_count']} | {_pct(c['stage1_rate'])} | {c['stage2_count']} | {_pct(c['stage2_rate'])} |"
                    )
            else:
                lines.append(f"| 排名 | 组合 | 候选人数 | 投递次数 | {s1_lbl}次数 | 投递{s1_lbl}率 |")
                lines.append("|---:|---|---:|---:|---:|---:|")
                for rank, c in enumerate(cells, 1):
                    lines.append(
                        f"| {rank} | {c['cell']} | {c['candidates']} | {c['applications']} | "
                        f"{c['stage1_count']} | {_pct(c['stage1_rate'])} |"
                    )
        else:
            if has_s2:
                lines.append(f"| Rank | Combination | Subjects | Apps | {s1_lbl} | Rate | {s2_lbl} | Rate |")
                lines.append("|---:|---|---:|---:|---:|---:|---:|---:|")
                for rank, c in enumerate(cells, 1):
                    lines.append(
                        f"| {rank} | {c['cell']} | {c['candidates']} | {c['applications']} | "
                        f"{c['stage1_count']} | {_pct(c['stage1_rate'])} | {c['stage2_count']} | {_pct(c['stage2_rate'])} |"
                    )
            else:
                lines.append(f"| Rank | Combination | Subjects | Apps | {s1_lbl} | Rate |")
                lines.append("|---:|---|---:|---:|---:|---:|")
                for rank, c in enumerate(cells, 1):
                    lines.append(
                        f"| {rank} | {c['cell']} | {c['candidates']} | {c['applications']} | "
                        f"{c['stage1_count']} | {_pct(c['stage1_rate'])} |"
                    )
        lines.append("")

    # A4. Sample fictional subject cards
    subjects = plan.get("subjects") or []
    if subjects:
        step = max(1, len(subjects) // 6)
        samples = subjects[::step][:6]
        lines.append("### 虚拟样本卡片抽样" if zh else "### Sample Fictional Subject Cards")
        lines.append("")
        for s in samples:
            lines.append(f"- `#{s['id']}` {s['card_line']}")
        lines.append("")

    # A5. Sample independent evaluator decisions log
    decisions = (eval_rec or {}).get("decisions") or []
    if decisions:
        lines.append(
            f"### 独立评审筛选日志抽样（展示前 {min(15, len(decisions))} / {len(decisions)} 岗）"
            if zh else f"### Sample Evaluator Decisions (First {min(15, len(decisions))} / {len(decisions)})"
        )
        lines.append("")
        if zh:
            lines.append(f"| 岗位 | 评审人设 | 收到份数 | {s1_lbl}入选编号 | {s2_lbl}编号 | 筛选理由 |" if has_s2 else f"| 岗位 | 评审人设 | 收到份数 | {s1_lbl}入选编号 | 筛选理由 |")
            lines.append("|---|---|---:|---|---|---|" if has_s2 else "|---|---|---:|---|---|")
            for dec in decisions[:15]:
                s1_ids = ", ".join(f"#{x}" for x in (dec.get("stage1") or []))
                s2_ids = ", ".join(f"#{x}" for x in (dec.get("stage2") or []))
                rsn = (dec.get("reason") or "—").replace("|", "/")
                pers = (dec.get("persona") or "").replace("|", "/")[:24]
                if has_s2:
                    lines.append(f"| {dec['company']} | {pers} | {dec['pool_size']} | {s1_ids} | {s2_ids} | {rsn} |")
                else:
                    lines.append(f"| {dec['company']} | {pers} | {dec['pool_size']} | {s1_ids} | {rsn} |")
        else:
            lines.append(f"| Evaluator | Pool | {s1_lbl} IDs | {s2_lbl} IDs | Rationale |" if has_s2 else f"| Evaluator | Pool | {s1_lbl} IDs | Rationale |")
            lines.append("|---|---:|---|---|---|" if has_s2 else "|---|---:|---|---|")
            for dec in decisions[:15]:
                s1_ids = ", ".join(f"#{x}" for x in (dec.get("stage1") or []))
                s2_ids = ", ".join(f"#{x}" for x in (dec.get("stage2") or []))
                rsn = (dec.get("reason") or "—").replace("|", "/")
                if has_s2:
                    lines.append(f"| {dec['company']} | {dec['pool_size']} | {s1_ids} | {s2_ids} | {rsn} |")
                else:
                    lines.append(f"| {dec['company']} | {dec['pool_size']} | {s1_ids} | {rsn} |")
        lines.append("")

    md = "\n".join(lines).strip() + "\n"
    return {
        "title": title,
        "summary": spec["summary"],
        "markdown": md,
        "narrative_audit": {"template": "experiment", "llm_ok": tot["llm_ok_evaluators"], "total_evaluators": tot["evaluators"]},
    }
