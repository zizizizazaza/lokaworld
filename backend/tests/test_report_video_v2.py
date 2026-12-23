"""Unit tests for the upgraded editorial video module (video_assets + report_video)."""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw

SERVICES_DIR = Path(__file__).resolve().parents[1] / "app" / "services"
if str(SERVICES_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICES_DIR))

from video_assets import (  # noqa: E402
    PALETTES,
    cut_flat_bg,
    extract_discussion_quotes,
    normalize_exhibit_for_video,
    pick_default_theme,
)
from report_video import (  # noqa: E402
    SCENE_TYPES,
    build_player_html,
    generate_storyboard,
    sanitize_storyboard,
)


def test_cut_flat_bg_removes_exterior_and_keeps_interior():
    # Create a 200x200 flat #E9E9EE image with a colored circle + white interior dot
    im = Image.new("RGB", (200, 200), (233, 233, 238))
    draw = ImageDraw.Draw(im)
    draw.ellipse((45, 45, 155, 155), fill=(200, 62, 43))
    # Interior white highlight (same lightness as bg, must NOT be eaten by flood fill!)
    draw.ellipse((85, 85, 115, 115), fill=(235, 235, 240))
    buf = io.BytesIO()
    im.save(buf, format="PNG")

    cut = cut_flat_bg(buf.getvalue())
    assert cut is not None
    out = Image.open(io.BytesIO(cut)).convert("RGBA")
    # Tight-cropped smaller than original 200x200
    assert out.width < 150 and out.height < 150
    # Corner must be transparent
    assert out.getpixel((0, 0))[3] == 0
    # Center interior dot must stay opaque (flood-fill only eats exterior!)
    assert out.getpixel((out.width // 2, out.height // 2))[3] == 255


def test_normalize_exhibit_bar_and_line():
    bar_ex = {
        "title": "各定价档位购买意愿",
        "unit": "%",
        "labels": ["99元", "129元", "169元"],
        "values": [68, 44, 22],
    }
    norm_bar = normalize_exhibit_for_video(bar_ex)
    assert norm_bar is not None
    assert norm_bar["kind"] == "bar"
    assert len(norm_bar["bars"]) == 3

    line_ex = {
        "title": "6轮竞价成交均价",
        "unit": "万元",
        "x": ["R1", "R2", "R3", "R4"],
        "series": [{"name": "成交均价", "values": [613, 639, 648, 639]}],
    }
    norm_line = normalize_exhibit_for_video(line_ex)
    assert norm_line is not None
    assert norm_line["kind"] == "line"
    assert norm_line["series"][0]["values"] == [613.0, 639.0, 648.0, 639.0]


def test_extract_discussion_quotes_and_fallback_storyboard(tmp_path: Path):
    (tmp_path / "05b_personal_v2.json").write_text(
        json.dumps({
            "posts": [
                {
                    "author": "詹欣",
                    "persona": "年轻单身养宠白领",
                    "content": "我挺想给猫戴的，可169一个月实在超预算了，基础版99还行。",
                }
            ]
        }, ensure_ascii=False),
        encoding="utf-8",
    )
    report_md = """# 智能宠物健康监测项圈定价调研

## 1. 结论
50 位虚拟宠物主调研显示，99元基础版转化意愿达 68%，169元旗舰版仅 22%。

[[exhibit]]
{"title": "不同价格档位购买意愿", "unit": "%", "labels": ["99元基础版", "169元旗舰版"], "values": [68, 22]}
[[/exhibit]]

## 2. 关键分歧
价格敏感群体更看重月费负担，而不是额外的高阶监测功能。
"""
    (tmp_path / "05c_report.md").write_text(report_md, encoding="utf-8")

    quotes = extract_discussion_quotes(tmp_path)
    assert len(quotes) == 1
    assert quotes[0]["speaker"] == "詹欣"

    sb = generate_storyboard(report_md, complete_fn=None, project_dir=tmp_path)
    assert sb["theme"] == "editorial_paper"
    types = [s["type"] for s in sb["scenes"]]
    assert "photo_split" in types
    assert "chart" in types
    assert "evidence" in types
    assert "prop_spotlight" in types
    assert types[-1] == "outro"


def test_build_player_html_all_themes_and_scenes():
    raw = {
        "title": "学区改善房竞价推演",
        "theme": "forest_ledger",
        "scenes": [
            {
                "chapter": "开场", "type": "photo_split", "badge": "实景",
                "kicker": "LOKA", "headline": "80套学区房与240位买家",
                "sub": "供需比 1:3 下的六轮竞价", "photo_query": "apartment skyline",
                "narration": "八十套学区房面对二百四十位买家，六轮竞价会如何演化。",
                "start_s": 0.0, "duration_s": 6.0, "end_s": 6.0, "audio_s": 5.5,
            },
            {
                "chapter": "价格走势", "type": "chart", "badge": "数据",
                "title": "六轮成交均价走势", "sub": "第三轮冲高后回落",
                "chart": {"kind": "line", "unit": "万元", "x": ["R1", "R2", "R3"], "series": [{"name": "均价", "values": [613, 639, 648]}]},
                "narration": "前两轮快速拉升，第三轮触顶六百四十八万。",
                "start_s": 6.0, "duration_s": 6.0, "end_s": 12.0, "audio_s": 5.5,
            },
            {
                "chapter": "买家原话", "type": "evidence", "badge": "访谈",
                "speaker": "高预算买家", "role": "A组", "source": "模拟讨论",
                "quote": "供给只有八十套，必须先加价锁定优质学区房源。",
                "highlight": "先加价锁定优质学区房源",
                "narration": "高预算组直言必须抢先加价锁定房源。",
                "start_s": 12.0, "duration_s": 6.0, "end_s": 18.0, "audio_s": 5.5,
            },
            {
                "chapter": "核心杠杆", "type": "prop_spotlight", "badge": "机制",
                "kicker": "杠杆", "headline": "决定成交价的三大变量",
                "bullets": ["高预算买家占比", "每轮放量节奏"],
                "prop_prompt": "miniature house model with brass key",
                "narration": "真正决定成交价的是高预算占比和放量节奏。",
                "start_s": 18.0, "duration_s": 6.0, "end_s": 24.0, "audio_s": 5.5,
            },
            {
                "chapter": "结语", "type": "outro", "badge": "Loka World",
                "brand": "Loka World", "slogan": "在行动前先看清未来",
                "narration": "这里是 Loka World，在行动前先看清未来。",
                "start_s": 24.0, "duration_s": 5.0, "end_s": 29.0, "audio_s": 4.5,
            },
        ],
    }
    sb = sanitize_storyboard(raw)
    assert sb is not None
    assert set(SCENE_TYPES) >= {"photo_split", "chart", "evidence", "prop_spotlight"}

    for theme_id in PALETTES:
        sb["theme"] = theme_id
        html_str = build_player_html(sb, 29.0)
        assert "__PAYLOAD_JSON__" not in html_str
        assert "__CSS_VARS__" not in html_str
        assert "window.__seek" in html_str
        assert "buildChartSvg" in html_str
        assert "ev-hl" in html_str


def test_pick_default_theme():
    assert pick_default_theme("80套学区改善房竞价拍卖") == "forest_ledger"
    assert pick_default_theme("茶饮9.9元补贴价格战博弈") == "cobalt_brief"
    assert pick_default_theme("智能宠物项圈50人用户调研") == "editorial_paper"
    assert pick_default_theme("新消费爆款社交网络传播") == "slate_teal"


def test_audio_synth_and_director_assembly(tmp_path: Path):
    import wave
    from video_audio import _synthesize_ambient_bgm, synthesize_sfx_track
    from video_director import _extract_code_blocks, assemble_director_html, load_gsap_js

    # 1. Vendored GSAP present
    gsap_js = load_gsap_js()
    assert len(gsap_js) > 50_000

    # 2. Procedural BGM & SFX produce valid 48kHz stereo WAVs
    bgm_wav = tmp_path / "bgm.wav"
    _synthesize_ambient_bgm(bgm_wav, duration_s=4.0)
    assert bgm_wav.exists() and bgm_wav.stat().st_size > 100_000
    with wave.open(str(bgm_wav), "rb") as wf:
        assert wf.getnchannels() == 2
        assert wf.getframerate() == 48000

    sfx_wav = synthesize_sfx_track(
        [
            {"type": "photo_split", "start_s": 0.0},
            {"type": "chart", "start_s": 2.0},
            {"type": "evidence", "start_s": 4.0},
            {"type": "hero_stat", "start_s": 6.0},
        ],
        total_duration_s=8.0,
        out_wav=tmp_path / "sfx.wav",
    )
    assert sfx_wav.exists() and sfx_wav.stat().st_size > 100_000

    # 3. Per-scene Director code extraction + HTML assembly
    raw_llm = """
```css
#sc-0 .title { font-size: 120px; font-weight: 900; }
```
```html
<div class="title">Hello Film</div>
```
```js
function buildScene_0(tl, sc, ASSETS) {
  const root = document.getElementById('sc-0');
  tl.fromTo(root.querySelector('.title'), { opacity: 0, y: 40 }, { opacity: 1, y: 0, duration: 0.4 }, 0);
}
window.buildScene_0 = buildScene_0;
```
"""
    css, html_b, js = _extract_code_blocks(raw_llm)
    assert "#sc-0" in css and "Hello Film" in html_b and "buildScene_0" in js

    sb = sanitize_storyboard({
        "title": "测试导演模式",
        "mode": "director",
        "theme": "obsidian_gold",
        "scenes": [{"chapter": "开场", "type": "quote", "line1": "A", "narration": "测试口播文案内容。", "start_s": 0.0, "end_s": 5.0, "duration_s": 5.0}],
    })
    assert sb is not None and sb["mode"] == "director"
    assembled = assemble_director_html(sb, 5.0, [(css, html_b, js)])
    assert "__GSAP_JS__" not in assembled
    assert "__DIRECTOR_JS_SCRIPTS__" not in assembled
    assert 'id="sc-js-0"' in assembled
    assert "window.__sceneTls" in assembled and "window.__seek" in assembled
    assert "d-ambient-grid" in assembled and "d-ambient-glow" in assembled
    assert "window.__extractAudioCues" in assembled


def test_keyframe_audio_cues_and_procedural_3d_prop(tmp_path: Path, monkeypatch):
    import wave
    from video_assets import generate_3d_prop
    from video_audio import synthesize_sfx_track

    # 1. Keyframe-locked SFX synthesis with whoosh/thud/pop/tick/sweep
    cues = [
        {"time": 0.25, "kind": "thud"},
        {"time": 1.60, "kind": "whoosh"},
        {"time": 2.40, "kind": "tick"},
        {"time": 3.10, "kind": "sweep"},
        {"time": 4.20, "kind": "pop"},
    ]
    sfx_wav = synthesize_sfx_track(
        [{"type": "photo_split", "start_s": 0.0}, {"type": "chart", "start_s": 3.0}],
        total_duration_s=6.0,
        out_wav=tmp_path / "sfx_cued.wav",
        audio_cues=cues,
    )
    assert sfx_wav.exists() and sfx_wav.stat().st_size > 100_000
    with wave.open(str(sfx_wav), "rb") as wf:
        assert wf.getnchannels() == 2
        assert wf.getframerate() == 48000

    # 2. Zero-key procedural 2.5D isometric editorial prop fallback
    for env_k in ("VIDEO_IMAGE_API_KEY", "OPENAI_IMAGE_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(env_k, raising=False)
    uri_tea = generate_3d_prop("bubble tea cup with price tag", "#E5B94E", tmp_path)
    assert uri_tea is not None and uri_tea.startswith("data:image/svg+xml;base64,")
    uri_coin = generate_3d_prop("stack of profit coins", "#2DD4BF", tmp_path)
    assert uri_coin is not None and uri_coin.startswith("data:image/svg+xml;base64,")
    assert uri_tea != uri_coin

    # 3. Layout archetypes rotate cleanly across scenes (no repetitive left-aligned monotony)
    from video_director import LAYOUT_ARCHETYPES, _pick_scene_layout

    sample_scenes = [
        {"type": "photo_split"},
        {"type": "hero_stat"},
        {"type": "compare"},
        {"type": "chart"},
        {"type": "evidence"},
        {"type": "prop_spotlight"},
        {"type": "outro"},
    ]
    picked = [_pick_scene_layout(i, sc)[0] for i, sc in enumerate(sample_scenes)]
    assert len(set(picked)) >= 5
    assert all(k in LAYOUT_ARCHETYPES for k in picked)
    assert picked[-1] == "center_monolith"


def test_v3_vertical_916_chrome_and_product_snapshots(tmp_path: Path):
    from video_director import assemble_director_html, get_video_dimensions
    from video_snapshots import (
        _build_agents_snapshot_html,
        _build_discussion_snapshot_html,
        _build_report_snapshot_html,
        _extract_agents_for_snapshot,
    )

    assert get_video_dimensions("16:9") == (1280, 720)
    assert get_video_dimensions("9:16") == (720, 1280)

    # 1. Product snapshot HTML renderers from real project artifacts
    (tmp_path / "05a_agents.json").write_text(
        json.dumps({
            "agents": [
                {"name": "决策者", "handle": "@本人", "category": "Protagonist", "bio": "年薪85k权衡读MBA", "actions": ["压缩开支", "评估回报"]},
                {"name": "当前雇主", "handle": "@雇主", "category": "Organization", "bio": "提供稳定年薪增长", "actions": ["留任激励"]},
            ]
        }, ensure_ascii=False),
        encoding="utf-8",
    )
    agents, total_n = _extract_agents_for_snapshot(tmp_path)
    assert total_n == 2 and agents[0]["name"] == "决策者"
    ag_html = _build_agents_snapshot_html(agents, total_n)
    assert "Agents · 2" in ag_html and "决策者" in ag_html

    rep_html = _build_report_snapshot_html(
        "MBA vs Keep Job",
        [{"kind": "bar", "title": "满意度", "unit": "", "bars": [{"label": "读MBA", "value": 6.02}, {"label": "继续上班", "value": 6.1}]}],
        [("读MBA", "47.8%"), ("继续上班", "52.2%")],
    )
    assert "How the options compare" in rep_html and "47.8%" in rep_html

    disc_html = _build_discussion_snapshot_html([
        {"speaker": "AI Coding Agent", "role": "Tool", "quote": "I can speed up v1, not get 200 customers.", "source": "Round 2"}
    ])
    assert "I can speed up v1" in disc_html

    # 2. 9:16 vertical director HTML: 720x1280, bottom: 270px safe zone, 6-segment rail, frameless highlighted captions, snapshot & concept assets
    sb = sanitize_storyboard({
        "title": "$160K Job vs $19/mo AI App",
        "mode": "director",
        "aspect": "9:16",
        "theme": "obsidian_gold",
        "scenes": [
            {"chapter": "Hook", "type": "hero_stat", "stat": "88.2%", "narration": "Eighty eight percent failed.", "concept_prompt": "glowing glass wall silhouette", "start_s": 0.0, "end_s": 5.0, "duration_s": 5.0},
            {"chapter": "Agents", "type": "icon_card", "title": "200 Agents", "narration": "Two hundred agents simulated.", "snapshot_tab": "agents", "start_s": 5.0, "end_s": 10.0, "duration_s": 5.0},
        ],
    })
    assert sb is not None and sb["aspect"] == "9:16"
    assert sb["scenes"][0]["concept_prompt"] == "glowing glass wall silhouette"
    assert sb["scenes"][1]["snapshot_tab"] == "agents"
    sb["agent_count"] = 200
    sb["scenes"][0]["_concept_uri"] = "data:image/jpeg;base64,AAA"
    sb["scenes"][1]["_snapshot_uri"] = "data:image/png;base64,BBB"
    sb["scenes"][1]["_snapshot_label"] = "LIVE LOKA WORLD · AGENTS"

    html_916 = assemble_director_html(
        sb,
        10.0,
        [("", "<div>S0</div>", "function buildScene_0(){}"), ("", "<div>S1</div>", "function buildScene_1(){}")],
    )
    assert "width: 720px;" in html_916 and "height: 1280px;" in html_916
    assert "bottom: 155px;" in html_916
    assert "d-seg-rail" in html_916
    assert "__renderHighlightedCaption" in html_916
    assert "LIVE LOKA WORLD · AGENTS" in html_916
    assert "200 agents" in html_916

    # 3. Regression: [[exhibit]] JSON arrays must NEVER leak into fallback discussion quotes
    from video_snapshots import _extract_discussion_posts_for_snapshot

    json_leak_dir = tmp_path / "leak_test"
    json_leak_dir.mkdir()
    (json_leak_dir / "05c_report.md").write_text(
        '# Report\n[[exhibit]]\n{"title": "Trend", "values": [2.5, 7.8, 17.2, 37.2, 56.0, 75.0, 86.9]}\n[[/exhibit]]\n\n'
        '受访者原话：“我觉得这个价格太高了，根本不会买单。”\n',
        encoding="utf-8",
    )
    posts = _extract_discussion_posts_for_snapshot(json_leak_dir)
    assert posts and all("[" not in p["quote"] for p in posts)
    assert any("根本不会买单" in p["quote"] for p in posts)


def test_editorial_42_voice_profiles_and_request_option_parsing():
    from editorial_video_42 import VOICE_PROFILES, normalize_voice_profile

    assert normalize_voice_profile(None) == "male_calm"
    assert normalize_voice_profile("female_warm") == "female_warm"
    assert normalize_voice_profile("male_anchor") == "male_anchor"
    assert normalize_voice_profile("female_bright") == "female_bright"
    assert normalize_voice_profile("invalid_voice_drop_table") == "male_calm"

    for key in ("male_calm", "female_warm", "male_anchor", "female_bright"):
        assert key in VOICE_PROFILES
        assert VOICE_PROFILES[key]["zh"]["primary"].startswith("zh-CN-")
        assert VOICE_PROFILES[key]["en"]["primary"].startswith("en-US-")

    # Verify _parse_video_request_options in project.py without importing full LLM deps
    import ast
    proj_src = (Path(__file__).resolve().parents[1] / "app" / "api" / "project.py").read_text(encoding="utf-8")
    tree = ast.parse(proj_src)
    fn_node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_parse_video_request_options")
    ns = {}
    exec(compile(ast.Module(body=[fn_node], type_ignores=[]), "project.py", "exec"), ns)
    parse_fn = ns["_parse_video_request_options"]

    aspect, sub_lang, bonus, voice = parse_fn({
        "aspect": "9:16",
        "sub_lang": "bi",
        "voice": "female_warm",
    })
    assert aspect == "9:16"
    assert sub_lang == "bi"
    assert bonus is None
    assert voice == "female_warm"

    _, _, _, bad_voice = parse_fn({"voice": "../../etc/passwd"})
    assert bad_voice is None





