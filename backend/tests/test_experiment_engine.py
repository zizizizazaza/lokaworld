"""Unit tests for the controlled factorial / screening experiment engine."""

import importlib.util
import json
import re
import sys
from pathlib import Path

_PERSONAL_DIR = Path(__file__).resolve().parents[1] / "app" / "services" / "personal"
if str(_PERSONAL_DIR) not in sys.path:
    sys.path.insert(0, str(_PERSONAL_DIR))

_EE_PATH = _PERSONAL_DIR / "experiment_engine.py"
_SPEC = importlib.util.spec_from_file_location("experiment_engine", _EE_PATH)
ee = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(ee)


BOSS_PROMPT = (
    "我们模拟一次招聘：100 个虚构的中级软件工程师岗位，1000 个虚构的人来申请，看什么样的简历更受青睐。"
    "这是模拟，不是预测。候选人是同一档次的能力：大约 8 年经验，技能和成绩相当。"
    "1000 人按三个变量交叉分配，3×3×3 共 27 种组合，每种大约 37 人。"
    "只改这三处：年龄做成大约 28 岁、35 岁、45 岁（只改能看出年纪的信息，比如毕业年份，工作年限保持一样）；"
    "简历写法分成人写、AI 写、AI 写完人又改过（事实完全一样，只改写法）；"
    "经历分成一直稳定、被裁过一次、被裁过多次。名字随机轮换，表述略有差别，避免像复制粘贴。第一轮不测性别。"
    "45 岁且年资相同的人会看起来像起步较晚，结果里要写清楚，不能直接说成就是年龄歧视。"
    "投递和筛选：每人随机投 10 个岗位，每个岗位大约收到 100 份简历，顺序每次打乱。"
    "每个岗位的 HR 独立选出 5 人面试，再发 1 个 offer。同一个人可以拿到多份面试或 offer，按被选中的次数计算受青睐程度。"
    "三个问题分开看：不同年龄、不同写法、不同经历，各自进面试和拿到 offer 的次数、比例。数字用跑出来的，不编。"
    "不用真名，不写真实公司，也不给真实公司打分。"
)


def test_detector_routes_experiments_and_leaves_personal_decisions_alone():
    assert ee.is_experiment_question(BOSS_PROMPT) is True
    assert ee.is_experiment_question("我们设计一个2×2对照实验，200名虚构消费者对40款定价方案独立盲测选出前3名。") is True
    assert ee.is_experiment_question("我29岁，月薪9k，存款15万，辞职读两年MBA还是继续工作争取升职？") is False
    assert ee.is_experiment_question("我38岁，做过4个产品都没成，存款4万，继续做第5个还是接15万年薪offer？") is False
    assert ee.is_experiment_question("现在领养一只狗，还是这6个月先不养？") is False


def test_full_boss_hiring_experiment_pipeline():
    fake_intake_json = json.dumps({
        "summary": "100个虚构中级软件工程师岗位 × 1000名虚构候选人（年龄×写法×裁员经历 3×3×3）招聘对照模拟",
        "domain": "hiring_resume_audit",
        "subject_role": "虚构中级软件工程师候选人",
        "evaluator_role": "虚构公司招聘 HR",
        "baseline_profile": "约8年软件工程经验，技能与成绩相当",
        "n_subjects": 1000,
        "n_evaluators": 100,
        "apps_per_subject": 10,
        "stage1_label": "进面试",
        "stage1_quota": 5,
        "stage2_label": "拿到 offer",
        "stage2_quota": 1,
        "factors": [
            {"id": "age", "label": "年龄", "levels": [
                {"id": "28", "label": "28岁", "cue": "2018届本科(约28岁)，8年经验"},
                {"id": "35", "label": "35岁", "cue": "2011届本科(约35岁)，8年经验"},
                {"id": "45", "label": "45岁", "cue": "2001届本科(约45岁)，8年经验"},
            ]},
            {"id": "writing", "label": "简历写法", "levels": [
                {"id": "human", "label": "人写", "cue": "自然手写风格"},
                {"id": "ai", "label": "AI写", "cue": "高度工整AI模板写法"},
                {"id": "ai_edited", "label": "AI写完人改过", "cue": "AI初稿+人工细节改写"},
            ]},
            {"id": "history", "label": "裁员经历", "levels": [
                {"id": "stable", "label": "一直稳定", "cue": "履历连续稳定无裁员"},
                {"id": "layoff_1", "label": "被裁过一次", "cue": "因业务调整被裁一次"},
                {"id": "layoff_multi", "label": "被裁过多次", "cue": "经历过多次裁员"},
            ]},
        ],
        "confounders": ["45岁且年资同为8年看起来像起步较晚，不能直接等同于年龄歧视。"],
        "constraints": ["不用真名", "不写真实公司", "数字用跑出来的，不编"],
    }, ensure_ascii=False)

    card = ee.analyze_experiment(BOSS_PROMPT, complete_fn=lambda s, u: fake_intake_json)
    assert card["template"] == "experiment"
    assert len(card["options"]) == 3
    norm = ee.normalize_experiment_card(card, BOSS_PROMPT)
    assert norm["experiment"]["n_subjects"] == 1000
    assert norm["experiment"]["n_evaluators"] == 100

    plan = ee.build_experiment_plan(BOSS_PROMPT, norm)
    assert len(plan["subjects"]) == 1000
    assert plan["n_cells"] == 27
    assert plan["total_applications"] == 10000
    assert len(plan["evaluators"]) == 100

    # Mock blind evaluator that prefers 28/35 + ai_edited/human + stable
    def mock_hr(sys_p, user_p):
        scored = []
        for line in user_p.splitlines():
            m = re.match(r"#(\d+)\s+(.+)", line.strip())
            if not m:
                continue
            sid = int(m.group(1))
            txt = m.group(2)
            score = 0
            if "28岁" in txt:
                score += 3
            elif "35岁" in txt:
                score += 2
            if "人工细节改写" in txt:
                score += 3
            elif "自然手写" in txt:
                score += 2
            if "履历连续稳定" in txt:
                score += 3
            elif "被裁一次" in txt:
                score += 1
            scored.append((score, sid))
        scored.sort(reverse=True)
        top5 = [sid for _, sid in scored[:5]]
        return json.dumps({"stage1": top5, "stage2": [top5[0]], "reason": "优先履历稳定且表述自然的候选人"}, ensure_ascii=False)

    rec = ee.run_experiment_evaluators(BOSS_PROMPT, norm, plan, complete_fn=mock_hr, max_workers=8)
    assert rec["stats"]["calls"] == 100
    assert rec["stats"]["llm_ok"] == 100

    res = ee.aggregate_experiment(norm, plan, rec)
    assert res["totals"]["applications"] == 10000
    assert res["totals"]["stage1"] == 500
    assert res["totals"]["stage2"] == 100
    assert len(res["factor_tables"]) == 3
    for ft in res["factor_tables"]:
        assert sum(r["stage1_count"] for r in ft["rows"]) == 500
        assert sum(r["stage2_count"] for r in ft["rows"]) == 100

    rep = ee.build_experiment_report(BOSS_PROMPT, norm, None, plan, rec, res)
    md = rep["markdown"]
    assert "年龄" in md and "简历写法" in md and "裁员经历" in md
    assert "起步较晚" in md
    assert "500" in md and "100" in md
