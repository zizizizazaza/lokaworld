"""
report_video.py — Two-step script-editable, voiceover-driven black-gold explainer
video generator for Loka reports (16:9 1280x720, target ~1:30).

Workflow:
  Step 1 (Script):
    DeepSeek generates a 6-7 scene (~90s) structured storyboard JSON saved to
    05e_report_script.json. Users can inspect and edit every chapter label,
    headline, visual payload, and voiceover line in the frontend modal.
  Step 2 (Render):
    Using the confirmed/edited storyboard JSON, edge-tts synthesizes fixed-voice
    audio (zh-CN-XiaoxiaoNeural / en-US-ChristopherNeural), ffprobe measures
    exact durations, padding gently aligns total runtime near 1:30, and
    Playwright Chromium renders 1280x720 @ 24fps piped into FFmpeg → 05e_report.mp4.

Visual template (horizontal 16:9 black-gold editorial style):
  - Top brand bar + golden chapter-progress navigation bar across all scenes
  - Warm obsidian cinematic backdrop + serif/sans high-contrast white & amber-gold
  - 6 focused scene types:
      1. arrow     — [Left concept] ──→ [Right outcome] frosted glass cards + gold arrow
      2. icon_card — Wide frosted card: gold line icon + title/sub + big gold keyword
      3. hero_stat — Centered giant amber-gold number/percentage + italic top kicker
      4. compare   — Side-by-side black-gold option cards with winning gold highlight
      5. quote     — Two-line bold serif punchline with amber-gold highlighted phrase
      6. outro     — Brand signature + gold divider + slogan + AI disclaimer
  - Bottom-left subtle source badge (e.g. "• 模型模拟")
  - Clean single-language frameless cinema subtitles synced to edge-tts
"""

from __future__ import annotations

import asyncio
import html
import json
import logging
import math
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

SCRIPT_FILENAME = "05e_report_script.json"
VIDEO_FILENAME = "05e_report.mp4"
META_FILENAME = "05e_report_video.json"

VIDEO_WIDTH = 1280
VIDEO_HEIGHT = 720
VIDEO_FPS = 24
TARGET_DURATION_S = 90.0
DEFAULT_SCENE_PAD_S = 0.60

DEFAULT_VOICES = {
    "zh": ["zh-CN-XiaoxiaoNeural", "zh-CN-YunyangNeural"],
    "en": ["en-US-ChristopherNeural", "en-US-AndrewNeural"],
}

SCENE_TYPES = ("arrow", "icon_card", "hero_stat", "compare", "quote", "outro")

_RENDER_SEM = threading.Semaphore(1)
_JOBS_LOCK = threading.Lock()
_JOBS: Dict[str, Dict[str, Any]] = {}

CompleteFn = Callable[[str, str], str]
ProgressFn = Callable[[int, str], None]

_JSON_RE = re.compile(r"\{[\s\S]*\}")
_EXHIBIT_RE = re.compile(r"\[\[exhibit\]\]\s*(\{.*?\})\s*\[\[/exhibit\]\]", re.S)


# ─────────────────────────────────────────────────────────── availability ──

def check_dependencies() -> Tuple[bool, Optional[str]]:
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        return False, "ffmpeg/ffprobe not installed on server"
    try:
        import edge_tts  # noqa: F401
    except ImportError:
        return False, "edge-tts not installed on server"
    try:
        import playwright  # noqa: F401
    except ImportError:
        return False, "playwright not installed on server"
    return True, None


def _detect_lang(text: str) -> str:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text or ""))
    return "zh" if cjk >= 20 else "en"


def _clean_report_for_script(md: str) -> Tuple[str, List[Dict[str, Any]], str]:
    title_m = re.match(r"^#\s+(.+)$", md.strip(), re.M)
    title = title_m.group(1).strip() if title_m else "Loka Analysis Report"
    core = re.split(r"^##\s+(?:附录|Appendix)\b", md, maxsplit=1, flags=re.M)[0]
    exhibits: List[Dict[str, Any]] = []
    for m in _EXHIBIT_RE.finditer(core):
        try:
            exhibits.append(json.loads(m.group(1)))
        except Exception:
            pass
    core = _EXHIBIT_RE.sub("", core).strip()
    return core[:7000], exhibits, title


def estimate_duration_s(scenes: List[Dict[str, Any]], lang: str) -> float:
    """Quick client/server duration estimate (targets ~90s)."""
    total = 0.0
    for sc in scenes or []:
        txt = str(sc.get("narration") or "").strip()
        if lang == "zh":
            chars = len(re.sub(r"\s+", "", txt))
            dur = max(3.5, chars / 4.35 + DEFAULT_SCENE_PAD_S)
        else:
            words = len(txt.split())
            dur = max(3.5, words / 2.55 + DEFAULT_SCENE_PAD_S)
        total += dur
    return round(total, 1)


# ───────────────────────────────────────────────────────────── storyboard ──

def _storyboard_sys(lang: str) -> str:
    if lang == "zh":
        return (
            "你是一位顶级财经/决策解读短视频编导（黑金电影质感、节奏沉稳克制、每幕一个记忆点）。\n"
            "请把下面的模拟报告改编成一条 **约 1 分 30 秒（90 秒）** 的 6–7 幕解说脚本。\n\n"
            "严格要求：\n"
            "1. **只用报告里的真实数字和结论**，严禁编造任何数字，也严禁照抄示例数字。\n"
            "2. **总口播字数严格控制在 350–410 个汉字**（共 6–7 幕，每幕 narration 约 48–68 字，最后一幕 outro 约 25–40 字），确保按正常语速刚好约 1 分 30 秒。\n"
            "3. 每幕必须有一个简短的顶部章节标签 `chapter`（3–5 个汉字，如：核心矛盾、关键数字、方案对比、下行风险、现实摩擦、核实清单、结语），用于顶部金色进度导航条。\n"
            "4. 画面类型丰富搭配，从以下 6 种中选择（每幕必须合法，最后一幕必须是 outro）：\n"
            "   - `arrow`：因果/核心冲突双框箭头，字段 `left`、`right`（各<=8字）、`sub`（简短副标题）\n"
            "   - `hero_stat`：居中巨型金色数字，字段 `kicker`（顶部斜体小标<=14字）、`stat`（巨型数字如 43.2万 或 38.3%）、`sub`（下方一句解读<=28字）\n"
            "   - `compare`：左右双方案黑金对比卡，字段 `title`、`left`:{label,value,sub,win}、`right`:{label,value,sub,win}\n"
            "   - `icon_card`：居中宽幅磨砂信息卡，字段 `icon`（coins|shield|users|chart|clock|target）、`title`（<=14字）、`sub`（<=32字）、`keyword`（右侧大号金字<=8字）\n"
            "   - `quote`：两行震撼金句大字，字段 `line1`（<=14字）、`line2`（<=16字）、`highlight`（line2中要染金的关键词）\n"
            "   - `outro`：品牌结尾幕，字段 `brand`（Loka World）、`slogan`（<=14字）、`disclaimer`（简短免责声明）\n"
            "5. 每幕可带 `badge`（左下角小角标，如「模型模拟」「核心结论」「现实摩擦」）。\n"
            "6. 只输出严格合法的 JSON，不要任何多余文字。\n\n"
            "JSON 结构：\n"
            "{\n"
            '  "title": "视频主标题（<=22字）",\n'
            '  "brand": "Loka World",\n'
            '  "slogan": "在行动前先看清未来",\n'
            '  "scenes": [ { "chapter": "...", "type": "...", "badge": "模型模拟", "narration": "...", ... } ]\n'
            "}"
        )
    return (
        "You are a senior documentary-style explainer video producer (black-gold editorial aesthetic).\n"
        "Turn the simulation report into a **~1:30 (90-second)** narrated script of 6–7 scenes.\n\n"
        "STRICT RULES:\n"
        "1. Use ONLY real numbers and facts from the report. Never invent numbers or copy examples.\n"
        "2. Keep total narration to **205–240 English words** across 6–7 scenes (30–42 words per scene; 15–25 words for the final outro) so spoken runtime lands cleanly near 1:30.\n"
        "3. Every scene needs a short top-nav `chapter` label (2–3 words) for the golden chapter bar.\n"
        "4. Vary scene types from these 6 (final scene MUST be `outro`):\n"
        "   - `arrow`: `left`, `right`, `sub`\n"
        "   - `hero_stat`: `kicker`, `stat`, `sub`\n"
        "   - `compare`: `title`, `left`:{label,value,sub,win}, `right`:{label,value,sub,win}\n"
        "   - `icon_card`: `icon` (coins|shield|users|chart|clock|target), `title`, `sub`, `keyword`\n"
        "   - `quote`: `line1`, `line2`, `highlight` (substring of line2 to color gold)\n"
        "   - `outro`: `brand`, `slogan`, `disclaimer`\n"
        "5. Include `badge` (e.g. \"Simulation\", \"Key Verdict\", \"Risk\").\n"
        "6. Return ONLY valid JSON: {\"title\": \"...\", \"brand\": \"Loka World\", \"slogan\": \"...\", \"scenes\": [...]}"
    )


def sanitize_storyboard(obj: Any, fallback_title: str = "Loka Analysis Report",
                        lang: Optional[str] = None) -> Optional[Dict[str, Any]]:
    if not isinstance(obj, dict) or not isinstance(obj.get("scenes"), list):
        return None
    detected_lang = lang or obj.get("lang") or _detect_lang(
        str(obj.get("title") or "") + " " + " ".join(str(s.get("narration") or "") for s in obj["scenes"] if isinstance(s, dict))
    )
    icons = {"coins", "shield", "users", "chart", "clock", "target"}
    scenes: List[Dict[str, Any]] = []
    for idx, raw in enumerate(obj["scenes"][:9]):
        if not isinstance(raw, dict):
            continue
        stype = str(raw.get("type") or "").strip().lower()
        if stype not in SCENE_TYPES:
            stype = "quote"
        narration = re.sub(r"\s+", " ", str(raw.get("narration") or "")).strip()
        if not narration:
            continue
        chapter = str(raw.get("chapter") or f"第{idx + 1}幕" if detected_lang == "zh" else f"Part {idx + 1}").strip()[:14]
        badge = str(raw.get("badge") or ("模型模拟" if detected_lang == "zh" else "Simulation")).strip()[:16]
        sc: Dict[str, Any] = {
            "chapter": chapter,
            "type": stype,
            "badge": badge,
            "narration": narration[:380],
        }
        if stype == "arrow":
            sc["left"] = str(raw.get("left") or raw.get("title") or "方案 A").strip()[:22]
            sc["right"] = str(raw.get("right") or "结果").strip()[:22]
            sc["sub"] = str(raw.get("sub") or "").strip()[:70]
        elif stype == "hero_stat":
            sc["kicker"] = str(raw.get("kicker") or chapter).strip()[:32]
            sc["stat"] = str(raw.get("stat") or "—").strip()[:22]
            sc["sub"] = str(raw.get("sub") or "").strip()[:76]
        elif stype == "compare":
            L = raw.get("left") if isinstance(raw.get("left"), dict) else {}
            R = raw.get("right") if isinstance(raw.get("right"), dict) else {}
            sc["title"] = str(raw.get("title") or chapter).strip()[:48]
            sc["left"] = {
                "label": str(L.get("label") or "A").strip()[:26],
                "value": str(L.get("value") or "—").strip()[:22],
                "sub": str(L.get("sub") or "").strip()[:48],
                "win": bool(L.get("win")),
            }
            sc["right"] = {
                "label": str(R.get("label") or "B").strip()[:26],
                "value": str(R.get("value") or "—").strip()[:22],
                "sub": str(R.get("sub") or "").strip()[:48],
                "win": bool(R.get("win")),
            }
        elif stype == "icon_card":
            ic = str(raw.get("icon") or "chart").strip().lower()
            sc["icon"] = ic if ic in icons else "chart"
            sc["title"] = str(raw.get("title") or chapter).strip()[:32]
            sc["sub"] = str(raw.get("sub") or "").strip()[:76]
            sc["keyword"] = str(raw.get("keyword") or "").strip()[:16]
        elif stype == "quote":
            sc["line1"] = str(raw.get("line1") or raw.get("title") or chapter).strip()[:36]
            sc["line2"] = str(raw.get("line2") or "").strip()[:40]
            sc["highlight"] = str(raw.get("highlight") or "").strip()[:20]
        elif stype == "outro":
            sc["brand"] = str(raw.get("brand") or obj.get("brand") or "Loka World").strip()[:30]
            sc["slogan"] = str(raw.get("slogan") or obj.get("slogan") or (
                "在行动前先看清未来" if detected_lang == "zh" else "Test every decision before you commit"
            )).strip()[:48]
            sc["disclaimer"] = str(raw.get("disclaimer") or (
                "本片模拟数据由模型推断，非现实统计；内容由AI辅助生成，不构成任何建议"
                if detected_lang == "zh"
                else "Simulated outcomes are model-based estimates, not financial or legal advice."
            )).strip()[:100]
        scenes.append(sc)
    if not scenes:
        return None
    return {
        "title": str(obj.get("title") or fallback_title).strip()[:60],
        "brand": str(obj.get("brand") or "Loka World").strip()[:30],
        "slogan": str(obj.get("slogan") or (
            "在行动前先看清未来" if detected_lang == "zh" else "Test every decision before you commit"
        )).strip()[:48],
        "lang": detected_lang,
        "tone": str(obj.get("tone") or "rational").strip()[:24],
        "target_duration_s": TARGET_DURATION_S,
        "estimated_duration_s": estimate_duration_s(scenes, detected_lang),
        "scenes": scenes,
    }


def _fallback_storyboard(report_md: str, title: str, lang: str) -> Dict[str, Any]:
    sections = re.split(r"^##\s+", report_md, flags=re.M)[1:]
    bullets: List[str] = []
    for sec in sections[:5]:
        for line in sec.splitlines()[1:]:
            t = re.sub(r"[*_`#>|]", "", line).strip("-• ").strip()
            if len(t) >= 10:
                bullets.append(t[:80])
            if len(bullets) >= 8:
                break
    b = lambda i, d="": bullets[i] if i < len(bullets) else d  # noqa: E731
    if lang == "zh":
        scenes = [
            {"chapter": "核心问题", "type": "arrow", "badge": "模型模拟",
             "left": "直觉判断", "right": "推演验证", "sub": title[:34],
             "narration": f"面对{title}，靠直觉做决定往往容易忽略长期代价。我们用多智能体和上万次模拟，把每条路的真实账本摊开来看。"},
            {"chapter": "核心结论", "type": "icon_card", "badge": "核心结论",
             "icon": "chart", "title": "模拟给出的首要发现", "sub": b(0, title)[:50], "keyword": "先看底线",
             "narration": f"先看最核心的发现：{b(0, title)}。这决定了两个方案最本质的取舍方向。"},
            {"chapter": "关键对比", "type": "icon_card", "badge": "模型模拟",
             "icon": "coins", "title": "方案之间的真实差距", "sub": b(1, b(0, title))[:50], "keyword": "量化差距",
             "narration": f"进一步拆开看：{b(1, b(0, title))}。把隐性成本算进去之后，差距会比表面上更清楚。"},
            {"chapter": "风险与摩擦", "type": "icon_card", "badge": "现实摩擦",
             "icon": "shield", "title": "不能忽视的下行压力", "sub": b(2, "极端情景下的现金流与现实阻力")[:50], "keyword": "防清零",
             "narration": f"在多轮推演里，真正容易打翻原计划的往往不是平均值，而是最坏情景下的风险：{b(2, '需要提前预留安全垫')}。"},
            {"chapter": "行动清单", "type": "quote", "badge": "行动建议",
             "line1": "做决定前先核实关键假设", "line2": "把不确定变成可验证的数字", "highlight": "可验证的数字",
             "narration": f"所以在拍板之前，建议优先核实：{b(3, '最关键的金额、时间和外部承诺')}。把关键变量落到实处再行动。"},
            {"chapter": "结语", "type": "outro", "badge": "Loka World",
             "brand": "Loka World", "slogan": "在行动前先看清未来",
             "disclaimer": "本片模拟数据由模型推断，非现实统计；内容由AI辅助生成，不构成任何建议",
             "narration": "世界从不奖励盲目冲动，只奖励清醒的判断力。这里是 Loka World，在行动前先看清未来。"},
        ]
    else:
        scenes = [
            {"chapter": "The Choice", "type": "arrow", "badge": "Simulation",
             "left": "Intuition", "right": "Simulation", "sub": title[:48],
             "narration": f"When facing {title}, intuition alone hides long-term trade-offs. We ran thousands of simulated lives to see how each path actually plays out."},
            {"chapter": "Key Verdict", "type": "icon_card", "badge": "Key Verdict",
             "icon": "chart", "title": "Primary finding", "sub": b(0, title)[:60], "keyword": "Trade-off",
             "narration": f"Start with the core result: {b(0, title)}. That frames the real choice ahead."},
            {"chapter": "Comparison", "type": "icon_card", "badge": "Simulation",
             "icon": "coins", "title": "How the paths diverge", "sub": b(1, b(0, title))[:60], "keyword": "The Gap",
             "narration": f"Looking closer at the numbers: {b(1, b(0, title))}. Once hidden costs are included, the gap becomes much clearer."},
            {"chapter": "Downside", "type": "icon_card", "badge": "Risk",
             "icon": "shield", "title": "What could break the plan", "sub": b(2, "Tail risk and real-world friction")[:60], "keyword": "Tail Risk",
             "narration": f"What reverses decisions is rarely the median—it is the downside tail: {b(2, 'build a real buffer before committing')}."},
            {"chapter": "Verify First", "type": "quote", "badge": "Next Steps",
             "line1": "Verify the key assumptions first", "line2": "Turn guesswork into real numbers", "highlight": "real numbers",
             "narration": f"Before you commit, verify the highest-leverage assumptions: {b(3, 'confirm actual quotes, timelines, and commitments')}."},
            {"chapter": "Closing", "type": "outro", "badge": "Loka World",
             "brand": "Loka World", "slogan": "Test every decision before you commit",
             "disclaimer": "Simulated outcomes are model-based estimates, not financial or legal advice.",
             "narration": "Good decisions come from seeing the mechanics before you commit. This is Loka World."},
        ]
    return sanitize_storyboard({"title": title[:60], "scenes": scenes}, title, lang)


def generate_storyboard(report_md: str, complete_fn: Optional[CompleteFn] = None) -> Dict[str, Any]:
    core_md, exhibits, title = _clean_report_for_script(report_md)
    lang = _detect_lang(core_md or title)
    if complete_fn is None:
        try:
            from .llm_adapter import complete as _c
            complete_fn = lambda s, u: _c(s, u, temperature=0.35, max_tokens=2800)  # noqa: E731
        except Exception:
            complete_fn = None
    if complete_fn is not None:
        user = f"REPORT TITLE: {title}\n\nREPORT CONTENT:\n{core_md}"
        if exhibits:
            user += "\n\nCHART DATA:\n" + json.dumps(exhibits[:3], ensure_ascii=False)
        try:
            raw = complete_fn(_storyboard_sys(lang), user)
            m = _JSON_RE.search(raw or "")
            if m:
                parsed = json.loads(m.group(0))
                sb = sanitize_storyboard(parsed, title, lang)
                if sb and len(sb["scenes"]) >= 3:
                    return sb
        except Exception as e:
            logger.warning(f"report_video: storyboard LLM failed, using fallback: {e}")
    return _fallback_storyboard(core_md, title, lang)


def load_saved_script(project_dir: Path) -> Optional[Dict[str, Any]]:
    p = project_dir / SCRIPT_FILENAME
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return sanitize_storyboard(data)
    except Exception:
        return None


def save_script(project_dir: Path, storyboard: Dict[str, Any]) -> Dict[str, Any]:
    clean = sanitize_storyboard(storyboard)
    if not clean:
        raise ValueError("Invalid storyboard: at least one scene with narration is required")
    (project_dir / SCRIPT_FILENAME).write_text(
        json.dumps(clean, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return clean


def ensure_script(project_dir: Path, *, force: bool = False,
                  complete_fn: Optional[CompleteFn] = None) -> Dict[str, Any]:
    if not force:
        saved = load_saved_script(project_dir)
        if saved:
            return saved
    report_path = project_dir / "05c_report.md"
    if not report_path.exists():
        raise FileNotFoundError("05c_report.md not found")
    sb = generate_storyboard(report_path.read_text(encoding="utf-8"), complete_fn=complete_fn)
    return save_script(project_dir, sb)


TONE_PROMPTS: Dict[str, Dict[str, str]] = {
    "rational": {
        "zh": "理性客观、克制冷静，像高端商业分析栏目的解说口吻，重点用数据讲清楚权衡。",
        "en": "Calm, analytical, and balanced—like a top financial journalism explainer focused on clear trade-offs.",
    },
    "sharp": {
        "zh": "犀利直接、有观点、有冲击力，开头一针见血点破误区，句式短促有力，但仍严格忠于报告数据。",
        "en": "Sharp, punchy, and opinionated—hook with a bold insight and crisp short sentences while staying 100% faithful to the data.",
    },
    "story": {
        "zh": "自然口语化、像朋友面对面聊天或短视频博主讲故事，亲切好懂，避免书面官腔。",
        "en": "Warm, conversational storytelling—easy to follow like a thoughtful creator explaining a tough choice to a friend.",
    },
    "risk": {
        "zh": "重点强调下行风险、最坏情况、隐性成本和容易踩坑的地方，提醒观众先守住底线再看收益。",
        "en": "Emphasize downside risk, worst-case scenarios, hidden costs, and what could break the plan before chasing upside.",
    },
}


def rewrite_storyboard(
    report_md: str,
    storyboard: Dict[str, Any],
    *,
    instruction: str = "",
    tone: str = "",
    complete_fn: Optional[CompleteFn] = None,
) -> Dict[str, Any]:
    """Rewrite an existing storyboard according to a tone preset and/or user instruction."""
    core_md, exhibits, title = _clean_report_for_script(report_md)
    lang = storyboard.get("lang") or _detect_lang(core_md or title)
    tone_key = str(tone or storyboard.get("tone") or "rational").strip().lower()
    if tone_key not in TONE_PROMPTS:
        tone_key = "rational"
    tone_desc = TONE_PROMPTS[tone_key]["zh" if lang == "zh" else "en"]
    instr = str(instruction or "").strip()[:500]

    if complete_fn is None:
        try:
            from .llm_adapter import complete as _c
            complete_fn = lambda s, u: _c(s, u, temperature=0.45, max_tokens=2800)  # noqa: E731
        except Exception:
            complete_fn = None

    if complete_fn is not None:
        sys_prompt = _storyboard_sys(lang) + (
            "\n\nRewrite rules:\n"
            "- Keep all numbers strictly grounded in the original report.\n"
            "- Apply the requested tone and user rewrite instruction across the narration and on-screen copy.\n"
            "- Keep 6-7 scenes (~90s total) and keep the final scene as `outro`."
        )
        user_prompt = (
            f"REPORT TITLE: {title}\n\n"
            f"TARGET TONE ({tone_key}): {tone_desc}\n"
            + (f"USER REWRITE INSTRUCTION: {instr}\n" if instr else "")
            + "\nCURRENT STORYBOARD JSON:\n"
            + json.dumps(storyboard, ensure_ascii=False)
            + "\n\nORIGINAL REPORT REFERENCE (all numbers must stay accurate to this):\n"
            + core_md[:4500]
        )
        if exhibits:
            user_prompt += "\n\nCHART DATA:\n" + json.dumps(exhibits[:3], ensure_ascii=False)
        try:
            raw = complete_fn(sys_prompt, user_prompt)
            m = _JSON_RE.search(raw or "")
            if m:
                parsed = json.loads(m.group(0))
                parsed["tone"] = tone_key
                sb = sanitize_storyboard(parsed, title, lang)
                if sb and len(sb["scenes"]) >= 3:
                    return sb
        except Exception as e:
            logger.warning(f"report_video: rewrite LLM failed, keeping previous storyboard: {e}")

    fallback = sanitize_storyboard({**storyboard, "tone": tone_key}, title, lang)
    return fallback or _fallback_storyboard(core_md, title, lang)


def rewrite_script(
    project_dir: Path,
    *,
    instruction: str = "",
    tone: str = "",
    storyboard: Optional[Dict[str, Any]] = None,
    complete_fn: Optional[CompleteFn] = None,
) -> Dict[str, Any]:
    report_path = project_dir / "05c_report.md"
    if not report_path.exists():
        raise FileNotFoundError("05c_report.md not found")
    report_md = report_path.read_text(encoding="utf-8")
    base = sanitize_storyboard(storyboard) if isinstance(storyboard, dict) else None
    if base is None:
        base = load_saved_script(project_dir) or generate_storyboard(report_md, complete_fn=complete_fn)
    rewritten = rewrite_storyboard(
        report_md,
        base,
        instruction=instruction,
        tone=tone,
        complete_fn=complete_fn,
    )
    return save_script(project_dir, rewritten)


# ────────────────────────────────────────────────────────── edge-tts audio ──

def _probe_duration(path: Path) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        stderr=subprocess.STDOUT,
    ).decode("utf-8", errors="ignore").strip()
    return max(0.5, float(out))


async def _tts_one_async(text: str, voice: str, mp3_path: Path, rate: str = "+4%") -> List[Dict[str, Any]]:
    import edge_tts

    comm = edge_tts.Communicate(text=text, voice=voice, rate=rate)
    cues: List[Dict[str, Any]] = []
    with open(mp3_path, "wb") as f:
        async for chunk in comm.stream():
            ctype = chunk.get("type")
            if ctype == "audio":
                f.write(chunk["data"])
            elif ctype in ("WordBoundary", "SentenceBoundary"):
                offset_s = float(chunk.get("offset", 0)) / 1e7
                dur_s = float(chunk.get("duration", 0)) / 1e7
                txt = str(chunk.get("text") or "").strip()
                if txt:
                    cues.append({"start": offset_s, "end": offset_s + dur_s, "text": txt, "kind": ctype})
    return cues


def _build_caption_chunks(text: str, cues: List[Dict[str, Any]], audio_dur: float, lang: str) -> List[Dict[str, Any]]:
    sentence_cues = [c for c in cues if c["kind"] == "SentenceBoundary"]
    if sentence_cues:
        return [{"start": round(c["start"], 3), "end": round(c["end"], 3), "text": c["text"]}
                for c in sentence_cues]
    parts = [p.strip() for p in re.split(r"(?<=[。！？；，,.!?;])\s*", text) if p.strip()]
    if not parts:
        return [{"start": 0.0, "end": round(audio_dur, 3), "text": text}]
    merged: List[str] = []
    limit = 22 if lang == "zh" else 56
    for p in parts:
        if merged and len(merged[-1]) + len(p) <= limit:
            merged[-1] += ("" if lang == "zh" else " ") + p
        else:
            merged.append(p)
    total_chars = max(1, sum(len(x) for x in merged))
    out: List[Dict[str, Any]] = []
    cursor = 0.0
    for seg in merged:
        seg_dur = audio_dur * (len(seg) / total_chars)
        out.append({"start": round(cursor, 3), "end": round(cursor + seg_dur, 3), "text": seg})
        cursor += seg_dur
    return out


def synthesize_audio(storyboard: Dict[str, Any], work_dir: Path) -> Tuple[Path, float]:
    """Fixed-voice edge-tts synthesis with gentle padding toward TARGET_DURATION_S (90s)."""
    lang = storyboard.get("lang") or "zh"
    voices = list(DEFAULT_VOICES.get(lang, DEFAULT_VOICES["en"]))
    # Pick a slightly brisker rate if user wrote a long script so it still stays near ~1:30
    est = estimate_duration_s(storyboard["scenes"], lang)
    if est > 102:
        rate = "+12%" if lang == "zh" else "+10%"
    elif est > 94:
        rate = "+8%" if lang == "zh" else "+6%"
    else:
        rate = "+3%" if lang == "zh" else "+1%"

    async def _run_all():
        results = []
        for idx, sc in enumerate(storyboard["scenes"]):
            mp3 = work_dir / f"scene_{idx:02d}.mp3"
            cues: List[Dict[str, Any]] = []
            last_err = None
            for v in voices:
                try:
                    cues = await _tts_one_async(sc["narration"], v, mp3, rate=rate)
                    if mp3.exists() and mp3.stat().st_size > 200:
                        last_err = None
                        break
                except Exception as e:
                    last_err = e
            if last_err is not None:
                raise RuntimeError(f"edge-tts failed on scene {idx}: {last_err}")
            results.append((mp3, cues))
        return results

    loop = asyncio.new_event_loop()
    try:
        scene_files = loop.run_until_complete(_run_all())
    finally:
        loop.close()

    raw_durs = [_probe_duration(mp3) for mp3, _ in scene_files]
    raw_sum = sum(raw_durs)
    n_scenes = max(1, len(raw_durs))
    # Gently adjust inter-scene breathing room (0.35s .. 1.8s) to land close to 1:30
    desired_pad = (TARGET_DURATION_S - raw_sum) / n_scenes
    pad_s = max(0.35, min(1.80, desired_pad))

    padded_wavs: List[Path] = []
    t_cursor = 0.0
    for idx, (sc, (mp3, cues), audio_dur) in enumerate(zip(storyboard["scenes"], scene_files, raw_durs)):
        scene_dur = round(max(2.6, audio_dur + pad_s), 3)
        sc["start_s"] = round(t_cursor, 3)
        sc["duration_s"] = scene_dur
        sc["end_s"] = round(t_cursor + scene_dur, 3)
        sc["audio_s"] = round(audio_dur, 3)
        sc["captions"] = _build_caption_chunks(sc["narration"], cues, audio_dur, lang)
        t_cursor += scene_dur

        wav = work_dir / f"scene_{idx:02d}.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(mp3),
             "-af", f"apad=whole_dur={scene_dur:.3f}",
             "-ar", "48000", "-ac", "2", "-t", f"{scene_dur:.3f}", str(wav)],
            check=True,
        )
        padded_wavs.append(wav)

    concat_list = work_dir / "concat.txt"
    concat_list.write_text(
        "\n".join(f"file '{w.as_posix()}'" for w in padded_wavs),
        encoding="utf-8",
    )
    master_wav = work_dir / "narration.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
         "-i", str(concat_list), "-c", "copy", str(master_wav)],
        check=True,
    )
    return master_wav, round(t_cursor, 3)


# ─────────────────────────────────── Black-Gold Editorial 16:9 Template ──

def build_player_html(storyboard: Dict[str, Any], total_duration_s: float) -> str:
    """1280x720 black-gold editorial template with golden chapter progress bar."""
    payload_json = json.dumps({
        "title": storyboard["title"],
        "brand": storyboard.get("brand") or "Loka World",
        "slogan": storyboard.get("slogan") or "",
        "lang": storyboard.get("lang") or "zh",
        "totalDuration": total_duration_s,
        "scenes": storyboard["scenes"],
    }, ensure_ascii=False).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="{html.escape(storyboard.get('lang') or 'zh')}">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {VIDEO_WIDTH}px;
    height: {VIDEO_HEIGHT}px;
    overflow: hidden;
    background: #0B0A09;
    color: #F5F2EB;
    font-family: "Noto Serif CJK SC", "Source Han Serif SC", "Songti SC", "STSong", Georgia, "Noto Sans CJK SC", "Microsoft YaHei", serif;
    -webkit-font-smoothing: antialiased;
  }}
  .stage {{
    position: relative;
    width: {VIDEO_WIDTH}px;
    height: {VIDEO_HEIGHT}px;
    background:
      radial-gradient(760px 440px at 50% 48%, rgba(245, 176, 65, 0.13), transparent 68%),
      radial-gradient(640px 380px at 18% 82%, rgba(180, 120, 40, 0.08), transparent 65%),
      linear-gradient(180deg, #0D0C0B 0%, #151311 48%, #090807 100%);
    padding: 30px 64px 96px 64px;
    display: flex;
    flex-direction: column;
  }}
  .vignette {{
    position: absolute;
    inset: 0;
    background: radial-gradient(ellipse at center, transparent 52%, rgba(0, 0, 0, 0.72) 100%);
    pointer-events: none;
  }}

  /* ── Top Brand + Golden Chapter Navigation Bar ── */
  .header {{
    position: relative;
    z-index: 10;
    margin-bottom: 18px;
  }}
  .brand-row {{
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    margin-bottom: 14px;
  }}
  .brand-left {{
    display: flex;
    align-items: baseline;
    gap: 14px;
  }}
  .brand-name {{
    font-size: 20px;
    font-weight: 800;
    letter-spacing: 0.04em;
    color: #F5F2EB;
  }}
  .brand-slogan {{
    font-family: "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", sans-serif;
    font-size: 13px;
    color: #D4A152;
    letter-spacing: 0.06em;
  }}
  .brand-time {{
    font-family: "Inter", "Noto Sans CJK SC", monospace;
    font-size: 13px;
    color: rgba(245, 242, 235, 0.45);
    font-variant-numeric: tabular-nums;
  }}
  .chapters {{
    display: flex;
    gap: 10px;
    width: 100%;
  }}
  .ch-item {{
    flex: 1;
    display: flex;
    flex-direction: column;
    gap: 6px;
    min-width: 0;
  }}
  .ch-label {{
    font-family: "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", sans-serif;
    font-size: 14px;
    font-weight: 700;
    color: rgba(245, 242, 235, 0.42);
    text-align: center;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }}
  .ch-item.is-done .ch-label {{ color: rgba(245, 242, 235, 0.74); }}
  .ch-item.is-active .ch-label {{ color: #F5B041; }}
  .ch-rail {{
    height: 3px;
    width: 100%;
    background: rgba(255, 255, 255, 0.14);
    border-radius: 2px;
    overflow: hidden;
  }}
  .ch-fill {{
    height: 100%;
    width: 0%;
    background: linear-gradient(90deg, #D98E26, #F8C466);
    box-shadow: 0 0 8px rgba(245, 176, 65, 0.65);
  }}

  /* ── Main Center Canvas ── */
  .canvas {{
    position: relative;
    z-index: 5;
    flex: 1;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
  }}

  /* 1. ARROW: [Left] ──→ [Right] */
  .arrow-row {{
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 36px;
    margin-bottom: 24px;
  }}
  .glass-box {{
    min-width: 280px;
    padding: 30px 44px;
    border-radius: 18px;
    background: rgba(255, 255, 255, 0.06);
    border: 1px solid rgba(245, 242, 235, 0.16);
    box-shadow: 0 24px 54px rgba(0, 0, 0, 0.55);
    text-align: center;
    font-size: 52px;
    font-weight: 900;
    color: #FFFFFF;
    letter-spacing: 0.02em;
  }}
  .glass-box.gold {{
    border-color: rgba(245, 176, 65, 0.45);
    color: #F5B041;
    background: rgba(245, 176, 65, 0.08);
  }}
  .arrow-svg {{
    width: 150px;
    height: 44px;
    filter: drop-shadow(0 0 12px rgba(245, 176, 65, 0.55));
  }}
  .scene-sub {{
    font-family: "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", sans-serif;
    font-size: 21px;
    color: rgba(245, 242, 235, 0.78);
    text-align: center;
    max-width: 860px;
    line-height: 1.45;
  }}

  /* 2. HERO STAT: Giant amber-gold number */
  .stat-wrap {{
    text-align: center;
  }}
  .stat-kicker {{
    font-size: 28px;
    font-style: italic;
    font-weight: 700;
    color: #E2B366;
    margin-bottom: 10px;
    letter-spacing: 0.04em;
  }}
  .stat-mega {{
    font-family: "Inter", "Noto Sans CJK SC", sans-serif;
    font-size: 132px;
    font-weight: 900;
    line-height: 1.05;
    letter-spacing: -0.03em;
    font-variant-numeric: tabular-nums;
    background: linear-gradient(180deg, #FDE3A7 0%, #F5B041 55%, #C77E1A 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    filter: drop-shadow(0 16px 36px rgba(245, 176, 65, 0.28));
    margin-bottom: 18px;
  }}

  /* 3. ICON CARD: Wide frosted glass card with icon + title/sub + gold keyword */
  .icard {{
    width: 100%;
    max-width: 920px;
    display: flex;
    align-items: center;
    gap: 32px;
    padding: 38px 44px;
    border-radius: 22px;
    background: rgba(255, 255, 255, 0.06);
    border: 1px solid rgba(245, 242, 235, 0.16);
    box-shadow: 0 28px 60px rgba(0, 0, 0, 0.58);
  }}
  .icard-ico {{
    flex: 0 0 84px;
    height: 84px;
    border-radius: 50%;
    border: 1.5px solid rgba(245, 176, 65, 0.55);
    background: rgba(245, 176, 65, 0.09);
    display: flex;
    align-items: center;
    justify-content: center;
    color: #F5B041;
  }}
  .icard-ico svg {{ width: 38px; height: 38px; }}
  .icard-mid {{ flex: 1; }}
  .icard-t {{
    font-size: 38px;
    font-weight: 900;
    color: #FFFFFF;
    margin-bottom: 10px;
    line-height: 1.25;
  }}
  .icard-s {{
    font-family: "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", sans-serif;
    font-size: 20px;
    line-height: 1.5;
    color: rgba(245, 242, 235, 0.72);
  }}
  .icard-kw {{
    flex: 0 0 auto;
    font-size: 54px;
    font-weight: 900;
    color: #F5B041;
    letter-spacing: 0.02em;
    text-shadow: 0 6px 24px rgba(245, 176, 65, 0.28);
    padding-left: 12px;
  }}

  /* 4. COMPARE: Dual black-gold option cards */
  .cmp-title {{
    font-size: 34px;
    font-weight: 900;
    color: #F5F2EB;
    margin-bottom: 28px;
    text-align: center;
  }}
  .cmp-grid {{
    width: 100%;
    max-width: 960px;
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 32px;
  }}
  .cmp-card {{
    padding: 36px 34px;
    border-radius: 20px;
    background: rgba(255, 255, 255, 0.05);
    border: 1px solid rgba(245, 242, 235, 0.14);
    box-shadow: 0 24px 52px rgba(0, 0, 0, 0.55);
    text-align: center;
  }}
  .cmp-card.is-win {{
    background: linear-gradient(180deg, rgba(245, 176, 65, 0.14) 0%, rgba(245, 176, 65, 0.04) 100%);
    border-color: rgba(245, 176, 65, 0.55);
  }}
  .cmp-lbl {{
    font-family: "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", sans-serif;
    font-size: 21px;
    font-weight: 700;
    color: rgba(245, 242, 235, 0.80);
    margin-bottom: 16px;
  }}
  .cmp-val {{
    font-family: "Inter", "Noto Sans CJK SC", sans-serif;
    font-size: 62px;
    font-weight: 900;
    font-variant-numeric: tabular-nums;
    color: #FFFFFF;
    margin-bottom: 12px;
  }}
  .cmp-card.is-win .cmp-val {{ color: #F5B041; }}
  .cmp-sub {{
    font-family: "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", sans-serif;
    font-size: 17px;
    color: rgba(245, 242, 235, 0.65);
  }}

  /* 5. QUOTE: Two-line bold serif punchline */
  .quote-wrap {{
    text-align: center;
    max-width: 1020px;
  }}
  .quote-line {{
    font-size: 58px;
    font-weight: 900;
    line-height: 1.38;
    color: #FFFFFF;
    letter-spacing: 0.02em;
    text-shadow: 0 8px 30px rgba(0, 0, 0, 0.65);
  }}
  .quote-gold {{ color: #F5B041; }}

  /* 6. OUTRO: Brand + gold line + slogan + disclaimer */
  .outro-wrap {{
    text-align: center;
    display: flex;
    flex-direction: column;
    align-items: center;
  }}
  .outro-brand {{
    font-size: 66px;
    font-weight: 900;
    color: #FFFFFF;
    letter-spacing: 0.03em;
    margin-bottom: 18px;
  }}
  .outro-line {{
    width: 240px;
    height: 2px;
    background: linear-gradient(90deg, transparent, #F5B041, transparent);
    margin-bottom: 22px;
  }}
  .outro-slogan {{
    font-size: 38px;
    font-weight: 800;
    color: #F5B041;
    letter-spacing: 0.04em;
    margin-bottom: 42px;
  }}
  .outro-disc {{
    font-family: "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", sans-serif;
    font-size: 14px;
    color: rgba(245, 242, 235, 0.45);
    letter-spacing: 0.02em;
  }}

  /* ── Bottom-left source badge (matches • 作者模拟) ── */
  .src-badge {{
    position: absolute;
    left: 64px;
    bottom: 92px;
    z-index: 12;
    font-family: "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", sans-serif;
    font-size: 14px;
    font-weight: 600;
    color: #E2B366;
    padding: 5px 12px;
    border-radius: 6px;
    background: rgba(15, 13, 10, 0.72);
    border: 1px solid rgba(245, 176, 65, 0.32);
  }}

  /* ── Bottom single-language frameless cinema subtitle ── */
  .caption-bar {{
    position: absolute;
    left: 64px;
    right: 64px;
    bottom: 28px;
    z-index: 15;
    text-align: center;
  }}
  .caption-text {{
    font-family: "Noto Serif CJK SC", "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", serif;
    font-size: 28px;
    font-weight: 800;
    line-height: 1.35;
    color: #FFFFFF;
    text-shadow: 0 3px 14px rgba(0, 0, 0, 0.95), 0 1px 3px rgba(0, 0, 0, 0.95);
    letter-spacing: 0.02em;
  }}
</style>
</head>
<body>
  <div class="stage">
    <div class="vignette"></div>
    <div class="header">
      <div class="brand-row">
        <div class="brand-left">
          <span class="brand-name" id="brandName">Loka World</span>
          <span class="brand-slogan" id="brandSlogan"></span>
        </div>
        <div class="brand-time" id="timeCode">00:00 / 01:30</div>
      </div>
      <div class="chapters" id="chapters"></div>
    </div>
    <div class="canvas" id="canvas"></div>
    <div class="src-badge" id="srcBadge"></div>
    <div class="caption-bar"><span class="caption-text" id="caption"></span></div>
  </div>
<script>
const DATA = {payload_json};
const brandNameEl = document.getElementById('brandName');
const brandSloganEl = document.getElementById('brandSlogan');
const timeCodeEl = document.getElementById('timeCode');
const chaptersEl = document.getElementById('chapters');
const canvasEl = document.getElementById('canvas');
const srcBadgeEl = document.getElementById('srcBadge');
const captionEl = document.getElementById('caption');
let lastIdx = -1;

const ICONS = {{
  coins: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><ellipse cx="12" cy="6" rx="7" ry="3"/><path d="M5 6v6c0 1.66 3.13 3 7 3s7-1.34 7-3V6"/><path d="M5 12v6c0 1.66 3.13 3 7 3s7-1.34 7-3v-6"/></svg>',
  shield: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>',
  users: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>',
  chart: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>',
  clock: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>',
  target: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/></svg>',
}};

function esc(s) {{
  return String(s || '').replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]));
}}
function fmtTime(sec) {{
  const s = Math.max(0, Math.floor(sec));
  return String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0');
}}
function easeOut(x) {{
  const t = Math.max(0, Math.min(1, x));
  return 1 - Math.pow(1 - t, 3);
}}

brandNameEl.textContent = DATA.brand || 'Loka World';
brandSloganEl.textContent = DATA.slogan ? '— ' + DATA.slogan : '';
chaptersEl.innerHTML = DATA.scenes.map((sc, i) => `
  <div class="ch-item" data-i="${{i}}">
    <div class="ch-label">${{esc(sc.chapter || ('0' + (i + 1)))}}</div>
    <div class="ch-rail"><div class="ch-fill"></div></div>
  </div>`).join('');

function renderScene(sc) {{
  srcBadgeEl.textContent = sc.badge ? '• ' + sc.badge : '';
  srcBadgeEl.style.display = (sc.badge && sc.type !== 'outro') ? 'block' : 'none';

  if (sc.type === 'arrow') {{
    canvasEl.innerHTML = `
      <div class="arrow-row">
        <div class="glass-box anim" data-d="0.04">${{esc(sc.left)}}</div>
        <svg class="arrow-svg anim" data-d="0.18" viewBox="0 0 150 44" fill="none">
          <line x1="6" y1="22" x2="132" y2="22" stroke="#F5B041" stroke-width="5" stroke-linecap="round"/>
          <polyline points="116,8 136,22 116,36" stroke="#F5B041" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>
        </svg>
        <div class="glass-box gold anim" data-d="0.28">${{esc(sc.right)}}</div>
      </div>
      ${{sc.sub ? `<div class="scene-sub anim" data-d="0.38">${{esc(sc.sub)}}</div>` : ''}}
    `;
  }} else if (sc.type === 'hero_stat') {{
    canvasEl.innerHTML = `
      <div class="stat-wrap">
        <div class="stat-kicker anim" data-d="0.04">${{esc(sc.kicker)}}</div>
        <div class="stat-mega anim" data-d="0.12">${{esc(sc.stat)}}</div>
        ${{sc.sub ? `<div class="scene-sub anim" data-d="0.26">${{esc(sc.sub)}}</div>` : ''}}
      </div>
    `;
  }} else if (sc.type === 'icon_card') {{
    const ico = ICONS[sc.icon] || ICONS.chart;
    canvasEl.innerHTML = `
      <div class="icard anim" data-d="0.06">
        <div class="icard-ico">${{ico}}</div>
        <div class="icard-mid">
          <div class="icard-t">${{esc(sc.title)}}</div>
          ${{sc.sub ? `<div class="icard-s">${{esc(sc.sub)}}</div>` : ''}}
        </div>
        ${{sc.keyword ? `<div class="icard-kw anim" data-d="0.24">${{esc(sc.keyword)}}</div>` : ''}}
      </div>
    `;
  }} else if (sc.type === 'compare') {{
    const L = sc.left || {{}}, R = sc.right || {{}};
    canvasEl.innerHTML = `
      ${{sc.title ? `<div class="cmp-title anim" data-d="0.04">${{esc(sc.title)}}</div>` : ''}}
      <div class="cmp-grid">
        <div class="cmp-card ${{L.win ? 'is-win' : ''}} anim" data-d="0.12">
          <div class="cmp-lbl">${{esc(L.label)}}</div>
          <div class="cmp-val">${{esc(L.value)}}</div>
          <div class="cmp-sub">${{esc(L.sub)}}</div>
        </div>
        <div class="cmp-card ${{R.win ? 'is-win' : ''}} anim" data-d="0.22">
          <div class="cmp-lbl">${{esc(R.label)}}</div>
          <div class="cmp-val">${{esc(R.value)}}</div>
          <div class="cmp-sub">${{esc(R.sub)}}</div>
        </div>
      </div>
    `;
  }} else if (sc.type === 'quote') {{
    let l2 = esc(sc.line2 || '');
    const hl = esc(sc.highlight || '');
    if (hl && l2.includes(hl)) {{
      l2 = l2.replace(hl, `<span class="quote-gold">${{hl}}</span>`);
    }}
    canvasEl.innerHTML = `
      <div class="quote-wrap">
        <div class="quote-line anim" data-d="0.06">${{esc(sc.line1)}}</div>
        ${{l2 ? `<div class="quote-line anim" data-d="0.20">${{l2}}</div>` : ''}}
      </div>
    `;
  }} else if (sc.type === 'outro') {{
    canvasEl.innerHTML = `
      <div class="outro-wrap">
        <div class="outro-brand anim" data-d="0.06">${{esc(sc.brand || DATA.brand)}}</div>
        <div class="outro-line anim" data-d="0.16"></div>
        <div class="outro-slogan anim" data-d="0.22">${{esc(sc.slogan || DATA.slogan)}}</div>
        ${{sc.disclaimer ? `<div class="outro-disc anim" data-d="0.34">${{esc(sc.disclaimer)}}</div>` : ''}}
      </div>
    `;
  }}
}}

window.__seek = function(tSec) {{
  const total = Math.max(0.1, DATA.totalDuration || 1);
  const clamped = Math.max(0, Math.min(total - 0.001, tSec));
  timeCodeEl.textContent = fmtTime(clamped) + ' / ' + fmtTime(total);

  let idx = DATA.scenes.length - 1;
  for (let i = 0; i < DATA.scenes.length; i++) {{
    if (clamped < DATA.scenes[i].end_s) {{ idx = i; break; }}
  }}
  const sc = DATA.scenes[idx];
  const localT = Math.max(0, clamped - sc.start_s);
  const localPct = Math.max(0, Math.min(100, (localT / Math.max(0.1, sc.duration_s)) * 100));

  chaptersEl.querySelectorAll('.ch-item').forEach((el, i) => {{
    el.classList.toggle('is-done', i < idx);
    el.classList.toggle('is-active', i === idx);
    const fill = el.querySelector('.ch-fill');
    if (fill) fill.style.width = (i < idx ? 100 : (i === idx ? localPct : 0)).toFixed(1) + '%';
  }});

  if (idx !== lastIdx) {{
    lastIdx = idx;
    renderScene(sc);
  }}

  const fadeOut = Math.max(0, Math.min(1, (sc.duration_s - localT) / 0.25));
  canvasEl.querySelectorAll('.anim').forEach(el => {{
    const d = parseFloat(el.dataset.d || '0');
    const p = easeOut((localT - d) / 0.45);
    el.style.opacity = (p * fadeOut).toFixed(3);
    el.style.transform = `translateY(${{((1 - p) * 18).toFixed(1)}}px)`;
  }});

  const caps = sc.captions || [];
  let capText = '';
  for (let i = 0; i < caps.length; i++) {{
    if (localT >= caps[i].start && localT <= caps[i].end + 0.18) {{
      capText = caps[i].text;
      break;
    }}
  }}
  if (!capText && caps.length && localT <= (sc.audio_s || sc.duration_s)) {{
    capText = caps[caps.length - 1].text;
  }}
  captionEl.textContent = capText;
}};
window.__seek(0);
</script>
</body>
</html>"""


# ────────────────────────────────────────────────── Playwright + FFmpeg ──

def render_video_mp4(html_path: Path, audio_wav: Path, total_duration_s: float,
                     out_mp4: Path, progress_cb: Optional[ProgressFn] = None) -> None:
    from playwright.sync_api import sync_playwright

    total_frames = max(1, int(math.ceil(total_duration_s * VIDEO_FPS)))
    tmp_mp4 = out_mp4.with_suffix(".tmp.mp4")

    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "image2pipe", "-vcodec", "mjpeg", "-framerate", str(VIDEO_FPS), "-i", "-",
        "-i", str(audio_wav),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k",
        "-shortest", "-movflags", "+faststart",
        str(tmp_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
            page = browser.new_page(viewport={"width": VIDEO_WIDTH, "height": VIDEO_HEIGHT})
            page.goto(html_path.as_uri(), wait_until="load")
            for frame in range(total_frames):
                t = frame / VIDEO_FPS
                page.evaluate("t => window.__seek(t)", t)
                jpg = page.screenshot(type="jpeg", quality=92)
                proc.stdin.write(jpg)
                if progress_cb and (frame % VIDEO_FPS == 0 or frame == total_frames - 1):
                    pct = 30 + int(65 * (frame + 1) / total_frames)
                    progress_cb(pct, f"Rendering frames ({frame + 1}/{total_frames})")
            browser.close()
        proc.stdin.close()
        stderr = proc.stderr.read().decode("utf-8", errors="ignore") if proc.stderr else ""
        rc = proc.wait(timeout=240)
        if rc != 0:
            raise RuntimeError(f"ffmpeg exited with {rc}: {stderr[:400]}")
        tmp_mp4.replace(out_mp4)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
        if tmp_mp4.exists():
            tmp_mp4.unlink(missing_ok=True)
        raise


# ───────────────────────────────────────────────────────── public runner ──

def generate_report_video(project_dir: Path, *, force: bool = False,
                          storyboard: Optional[Dict[str, Any]] = None,
                          complete_fn: Optional[CompleteFn] = None,
                          progress_cb: Optional[ProgressFn] = None) -> Dict[str, Any]:
    out_mp4 = project_dir / VIDEO_FILENAME
    meta_path = project_dir / META_FILENAME
    if out_mp4.exists() and not force and storyboard is None and meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("status") == "done":
                return meta
        except Exception:
            pass

    ok, err = check_dependencies()
    if not ok:
        raise RuntimeError(err)

    t0 = time.time()
    if storyboard is not None:
        sb = save_script(project_dir, storyboard)
    else:
        if progress_cb:
            progress_cb(8, "Preparing video script...")
        sb = ensure_script(project_dir, force=False, complete_fn=complete_fn)

    with tempfile.TemporaryDirectory(prefix="loka_vid_") as tmp:
        work = Path(tmp)
        if progress_cb:
            progress_cb(16, "Synthesizing voiceover (edge-tts)...")
        master_wav, total_dur = synthesize_audio(sb, work)

        if progress_cb:
            progress_cb(28, "Building black-gold editorial deck...")
        html_path = work / "deck.html"
        html_path.write_text(build_player_html(sb, total_dur), encoding="utf-8")

        render_video_mp4(html_path, master_wav, total_dur, out_mp4, progress_cb=progress_cb)

    meta = {
        "status": "done",
        "progress": 100,
        "stage": "Ready",
        "title": sb["title"],
        "lang": sb.get("lang") or "zh",
        "duration_s": total_dur,
        "scenes": len(sb["scenes"]),
        "size_bytes": out_mp4.stat().st_size,
        "elapsed_s": round(time.time() - t0, 1),
        "generated_at": int(time.time()),
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def report_video_filename(project_dir: Path) -> str:
    meta_path = project_dir / META_FILENAME
    title = "Loka Report"
    if meta_path.exists():
        try:
            title = json.loads(meta_path.read_text(encoding="utf-8")).get("title") or title
        except Exception:
            pass
    safe = re.sub(r'[\\/:*?"<>|]+', "", title).strip()[:80] or "Loka Report"
    return f"{safe}.mp4"


# ────────────────────────────────────────────────────────── async job API ──

def get_video_status(project_id: str, project_dir: Path) -> Dict[str, Any]:
    with _JOBS_LOCK:
        job = dict(_JOBS.get(project_id) or {})
    if job and job.get("status") in ("queued", "running"):
        return job
    out_mp4 = project_dir / VIDEO_FILENAME
    meta_path = project_dir / META_FILENAME
    has_script = (project_dir / SCRIPT_FILENAME).exists()
    if out_mp4.exists() and meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("status") == "done":
                return {**meta, "has_script": has_script}
        except Exception:
            pass
    if job:
        return {**job, "has_script": has_script}
    ok, err = check_dependencies()
    return {"status": "idle", "progress": 0, "stage": "", "has_script": has_script,
            "available": ok, **({"error": err} if not ok else {})}


def start_video_job(project_id: str, project_dir: Path, *, force: bool = False,
                    storyboard: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    ok, err = check_dependencies()
    if not ok:
        return {"status": "error", "progress": 0, "stage": "Unavailable", "error": err}

    if storyboard is not None:
        # Validate & persist user's edited script immediately before queueing
        storyboard = save_script(project_dir, storyboard)
        force = True

    if not force:
        cur = get_video_status(project_id, project_dir)
        if cur.get("status") in ("queued", "running", "done"):
            return cur

    with _JOBS_LOCK:
        cur = _JOBS.get(project_id)
        if cur and cur.get("status") in ("queued", "running"):
            return dict(cur)
        state = {"status": "queued", "progress": 3, "stage": "Queued for rendering..."}
        _JOBS[project_id] = state

    def _update(pct: int, stage: str, status: str = "running", extra: Optional[Dict[str, Any]] = None):
        with _JOBS_LOCK:
            d = {"status": status, "progress": pct, "stage": stage}
            if extra:
                d.update(extra)
            _JOBS[project_id] = d

    def _worker():
        with _RENDER_SEM:
            _update(6, "Starting video render...")
            try:
                meta = generate_report_video(
                    project_dir,
                    force=force,
                    storyboard=storyboard,
                    progress_cb=lambda pct, st: _update(pct, st),
                )
                _update(100, "Ready", status="done", extra=meta)
            except Exception as e:
                logger.exception(f"report_video failed for {project_id}: {e}")
                _update(0, "Failed", status="error", extra={"error": str(e)[:300]})

    threading.Thread(target=_worker, name=f"report-video-{project_id}", daemon=True).start()
    return dict(state)
