"""Unit tests for the 3D studio-lit voiceover-driven report explainer video pipeline."""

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


def test_default_voices_match_configured_zh_and_en():
    assert rv.DEFAULT_VOICES["zh"][0] == "zh-CN-XiaoxiaoNeural"
    assert rv.DEFAULT_VOICES["en"][0] == "en-US-ChristopherNeural"


def test_clean_report_strips_appendix_and_extracts_title():
    core, exhibits, title = rv._clean_report_for_script(SAMPLE_MD)
    assert title == "个人决策推演：辞职读MBA vs 继续工作争取升职"
    assert "不应进入分镜输入" not in core
    assert "432,000" in core
    assert exhibits == []


def test_generate_storyboard_parses_3d_scene_types_and_builds_html():
    fake_json = json.dumps({
        "title": "辞职读MBA vs 继续工作",
        "scenes": [
            {"type": "cover", "kicker": "LOKA WORLD", "title": "辞职读MBA值不值？",
             "subtitle": "两年放弃 43.2 万工资的真实账本", "watermark": "?",
             "narration": "二十九岁拿到MBA录取，该辞职去读还是留下来工作？"},
            {"type": "vs", "kicker": "核心对决", "title": "拿着哪个更划算？",
             "left": {"label": "辞职读MBA", "value": "105.8万", "sub": "期末净资产"},
             "right": {"label": "继续工作", "value": "172.3万", "sub": "期末净资产", "win": True},
             "narration": "从期末净资产看，继续工作是一百七十二点三万，辞职读MBA是一百零五点八万。"},
            {"type": "columns", "kicker": "关键数据", "title": "核心数字拆解",
             "items": [{"label": "放弃工资", "value": 43.2, "display": "43.2万", "tone": "amber"},
                       {"label": "读MBA净资产", "value": 105.8, "display": "105.8万", "tone": "purple"},
                       {"label": "工作净资产", "value": 172.3, "display": "172.3万", "tone": "teal"}],
             "narration": "拆开看，两年少拿四十三点二万工资，七年后净资产差距达到六十六点五万。"},
            {"type": "gauge", "kicker": "关键概率", "title": "模拟胜率",
             "percent": 75, "label": "继续工作领先比例", "caption": "在75%的模拟情景中继续工作净资产更高",
             "narration": "模拟中继续工作在百分之七十五的情景下净资产更高。"},
            {"type": "checklist", "kicker": "行动建议", "title": "做决定前先核实",
             "items": [{"title": "核实奖学金金额", "sub": "确认是否能拿到10万减免", "status": "ok"},
                       {"title": "确认家庭现金流底线", "sub": "两年无薪期备用金是否充足", "status": "warn"}],
             "narration": "做决定前，先核实奖学金和家庭备用金。"},
        ],
    }, ensure_ascii=False)
    sb = rv.generate_storyboard(SAMPLE_MD, complete_fn=lambda s, u: fake_json)
    assert sb["lang"] == "zh"
    assert [s["type"] for s in sb["scenes"]] == ["cover", "vs", "columns", "gauge", "checklist"]
    t = 0.0
    for sc in sb["scenes"]:
        sc["start_s"] = t
        sc["duration_s"] = 4.0
        sc["end_s"] = t + 4.0
        sc["audio_s"] = 3.5
        sc["captions"] = rv._build_caption_chunks(sc["narration"], [], 3.5, "zh")
        t += 4.0
    html_doc = rv.build_player_html(sb, t)
    assert "window.__seek" in html_doc
    assert "vs-stage" in html_doc and "col-stage" in html_doc and "gauge-stage" in html_doc


def test_generate_storyboard_falls_back_cleanly_on_invalid_llm_output():
    sb = rv.generate_storyboard(SAMPLE_MD, complete_fn=lambda s, u: "not valid json")
    assert sb["lang"] == "zh"
    assert len(sb["scenes"]) >= 2
    assert all(sc["narration"] for sc in sb["scenes"])
