"""Unit tests for the two-step black-gold report explainer video pipeline."""

import importlib.util
import json
from pathlib import Path

_MOD_PATH = Path(__file__).resolve().parents[1] / "app" / "services" / "report_video.py"
_SPEC = importlib.util.spec_from_file_location("report_video", _MOD_PATH)
rv = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(rv)


SAMPLE_MD = """# 个人决策推演：辞职读MBA vs 继续工作争取升职

## 1. 结论

继续工作现金更稳，读MBA需要承担放弃工资与学费。

- **这两年读MBA会少拿多少工资** 辞职读MBA为 432,000 元，继续工作为 0 元。

## 2. 各方案差在哪

| 看什么 | 辞职读MBA | 继续工作争取升职 |
|---|---|---|
| 期末净资产 | 105.8 万元 | 172.3 万元 |

## 3. 做决定前，先核实什么

- **奖学金金额** 核实是否能拿到 10 万元奖学金。

## 附录

这里是很长的附录内容，不应进入分镜输入。
"""


def test_default_voices_and_target_duration():
    assert rv.DEFAULT_VOICES["zh"][0] == "zh-CN-XiaoxiaoNeural"
    assert rv.DEFAULT_VOICES["en"][0] == "en-US-ChristopherNeural"
    assert rv.TARGET_DURATION_S == 90.0


def test_clean_report_strips_appendix_and_extracts_title():
    core, exhibits, title = rv._clean_report_for_script(SAMPLE_MD)
    assert title == "个人决策推演：辞职读MBA vs 继续工作争取升职"
    assert "不应进入分镜输入" not in core
    assert "432,000" in core
    assert exhibits == []


def test_script_crud_and_black_gold_html(tmp_path):
    (tmp_path / "05c_report.md").write_text(SAMPLE_MD, encoding="utf-8")
    fake_json = json.dumps({
        "title": "辞职读MBA vs 继续工作",
        "brand": "Loka World",
        "slogan": "在行动前先看清未来",
        "scenes": [
            {"chapter": "核心冲突", "type": "arrow", "badge": "模型模拟",
             "left": "辞职读研", "right": "机会成本", "sub": "两年无薪读MBA到底值不值",
             "narration": "二十九岁拿到全日制MBA录取，辞职去读还是留下来争取升职？我们用模拟把真实账本摊开。"},
            {"chapter": "关键数字", "type": "hero_stat", "badge": "核心结论",
             "kicker": "两年直接放弃的工资", "stat": "43.2万", "sub": "这还没算35万学费和生活费",
             "narration": "第一笔硬账是工资损失：两年全职读书直接放弃四十三点二万元工资，还不算三十五万学费和生活费。"},
            {"chapter": "方案对比", "type": "compare", "badge": "模型模拟",
             "title": "7年后期末净资产中位数",
             "left": {"label": "辞职读MBA", "value": "105.8万", "sub": "模拟中位数", "win": False},
             "right": {"label": "继续工作", "value": "172.3万", "sub": "模拟中位数", "win": True},
             "narration": "拉长到七年来看，继续工作净资产中位数是一百七十二点三万元，辞职读MBA是一百零五点八万元。"},
            {"chapter": "现实摩擦", "type": "icon_card", "badge": "现实摩擦",
             "icon": "shield", "title": "资金见底与家庭分担", "sub": "存款25万覆盖不了35万总开销", "keyword": "先留底线",
             "narration": "更重要的是现金流底线，现有存款二十五万覆盖不了总开销，必须提前和伴侣对齐家庭支出分担。"},
            {"chapter": "核实清单", "type": "quote", "badge": "行动建议",
             "line1": "做决定前先核实奖学金", "line2": "把不确定变成可验证的数字", "highlight": "可验证的数字",
             "narration": "拍板之前，先确认能否拿到十万元奖学金，再核对备用金能撑多久。"},
            {"chapter": "结语", "type": "outro", "badge": "Loka World",
             "brand": "Loka World", "slogan": "在行动前先看清未来",
             "disclaimer": "本片模拟数据由模型推断，非现实统计；不构成任何建议",
             "narration": "这里是 Loka World，在行动前先看清未来。"},
        ],
    }, ensure_ascii=False)

    sb = rv.ensure_script(tmp_path, force=True, complete_fn=lambda s, u: fake_json)
    assert [s["type"] for s in sb["scenes"]] == ["arrow", "hero_stat", "compare", "icon_card", "quote", "outro"]
    assert sb["estimated_duration_s"] > 30

    # User edits scene 1 narration and saves
    sb["scenes"][0]["narration"] = "修改后的开场白。"
    saved = rv.save_script(tmp_path, sb)
    assert saved["scenes"][0]["narration"] == "修改后的开场白。"
    reloaded = rv.load_saved_script(tmp_path)
    assert reloaded["scenes"][0]["narration"] == "修改后的开场白。"

    t = 0.0
    for sc in reloaded["scenes"]:
        sc["start_s"] = t
        sc["duration_s"] = 15.0
        sc["end_s"] = t + 15.0
        sc["audio_s"] = 14.0
        sc["captions"] = rv._build_caption_chunks(sc["narration"], [], 14.0, "zh")
        t += 15.0
    html_doc = rv.build_player_html(reloaded, t)
    assert "window.__seek" in html_doc
    assert "ch-rail" in html_doc and "43.2万" in html_doc and "可验证的数字" in html_doc


def test_generate_storyboard_falls_back_cleanly_on_invalid_llm_output():
    sb = rv.generate_storyboard(SAMPLE_MD, complete_fn=lambda s, u: "not valid json")
    assert sb["lang"] == "zh"
    assert len(sb["scenes"]) >= 4
    assert sb["scenes"][-1]["type"] == "outro"


def test_rewrite_script_applies_tone_and_instruction(tmp_path):
    (tmp_path / "05c_report.md").write_text(SAMPLE_MD, encoding="utf-8")
    seen = {}

    def fake_complete(sys_p, user_p):
        seen["sys"] = sys_p
        seen["user"] = user_p
        return json.dumps({
            "title": "辞职读MBA vs 继续工作",
            "brand": "Loka World",
            "slogan": "在行动前先看清未来",
            "scenes": [
                {"chapter": "直接开炮", "type": "arrow", "badge": "模型模拟",
                 "left": "辞职读研", "right": "43.2万缺口", "sub": "两年无薪的真实代价",
                 "narration": "别急着辞职读MBA，先算清楚直接少拿的四十三点二万工资。"},
                {"chapter": "硬账对比", "type": "hero_stat", "badge": "核心结论",
                 "kicker": "两年直接放弃的工资", "stat": "43.2万", "sub": "还没算学费开销",
                 "narration": "继续工作净资产一百七十二点三万，辞职读研只有一百零五点八万。"},
                {"chapter": "结语", "type": "outro", "badge": "Loka World",
                 "brand": "Loka World", "slogan": "在行动前先看清未来",
                 "narration": "先看清数字再拍板，这里是 Loka World。"},
            ],
        }, ensure_ascii=False)

    rewritten = rv.rewrite_script(
        tmp_path,
        tone="sharp",
        instruction="开头更有冲击力一点",
        complete_fn=fake_complete,
    )
    assert rewritten["tone"] == "sharp"
    assert "开头更有冲击力一点" in seen["user"]
    assert "TARGET TONE (sharp)" in seen["user"]
    assert rewritten["scenes"][0]["chapter"] == "直接开炮"
    reloaded = rv.load_saved_script(tmp_path)
    assert reloaded["tone"] == "sharp"
