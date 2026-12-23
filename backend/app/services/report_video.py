"""
report_video.py — Two-step script-editable, voiceover-driven editorial explainer
video generator for Loka reports (16:9 1280x720, target ~1:30).

Workflow:
  Step 1 (Script):
    LLM generates a 6-7 scene (~90s) structured storyboard JSON saved to
    05e_report_script.json, grounded in real report exhibits & Discussion quotes.
    Users can pick an editorial visual theme, edit voiceover copy, or tweak
    photo keywords / 3D prop prompts in the frontend modal.
  Step 2 (Render):
    - edge-tts synthesizes voiceover + synced captions
    - video_assets.py hydrates real photography (Pexels / Unsplash / Wikimedia)
      and optional AI 3D transparent prop cutouts (#E9E9EE -> feathered PNG)
    - Playwright Chromium renders 1280x720 @ 24fps piped into FFmpeg → 05e_report.mp4.

Scene types (10 editorial layouts, inspired by Vox / WSJ / wallstreet-explainer):
  1. photo_split    — 55/45 editorial split with real photo (Ken Burns) + bold headline
  2. chart          — Animated SVG bar / ranking / trend-line chart from report data
  3. evidence       — Tilted report/interview clipping with animated highlighter sweep
  4. prop_spotlight — Kinetic headline + floating 2.5D transparent 3D prop cutout
  5. arrow          — [Left concept] ──→ [Right outcome] causal transition
  6. hero_stat      — Giant typographic KPI number + optional atmospheric photo
  7. compare        — Side-by-side option cards with winning accent highlight
  8. icon_card      — Editorial callout card with icon/3D prop + key takeaway
  9. quote          — Two-line bold serif punchline with highlighted phrase
 10. outro          — Brand signature + accent divider + slogan + AI disclaimer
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

try:
    from .video_assets import (
        DEFAULT_THEME,
        PALETTES,
        extract_discussion_quotes,
        get_palette,
        hydrate_storyboard_assets,
        normalize_exhibit_for_video,
        pick_default_theme,
    )
    from .editorial_video_42 import (
        ENGINE_ID as EDITORIAL_42_ENGINE,
        build_42_storyboard,
        get_42_dimensions,
        normalize_voice_profile,
        render_42_video,
    )
    from .video_audio import mix_master_audio
    from .video_director import generate_director_html, get_video_dimensions
except ImportError:
    from editorial_video_42 import (  # type: ignore[no-redef]
        ENGINE_ID as EDITORIAL_42_ENGINE,
        build_42_storyboard,
        get_42_dimensions,
        normalize_voice_profile,
        render_42_video,
    )
    from video_assets import (  # type: ignore[no-redef]
        DEFAULT_THEME,
        PALETTES,
        extract_discussion_quotes,
        get_palette,
        hydrate_storyboard_assets,
        normalize_exhibit_for_video,
        pick_default_theme,
    )
    from video_audio import mix_master_audio  # type: ignore[no-redef]
    from video_director import generate_director_html, get_video_dimensions  # type: ignore[no-redef]

logger = logging.getLogger(__name__)

SCRIPT_FILENAME = "05e_report_script.json"
VIDEO_FILENAME = "05e_report.mp4"
META_FILENAME = "05e_report_video.json"

VIDEO_WIDTH = 1280
VIDEO_HEIGHT = 720
VIDEO_FPS = 24
TARGET_DURATION_S = 60.0
DEFAULT_SCENE_PAD_S = 0.16
OUTRO_HOLD_S = 1.10

DEFAULT_VOICES = {
    "zh": ["zh-CN-YunyangNeural", "zh-CN-XiaoxiaoNeural"],
    "en": ["en-US-AndrewMultilingualNeural", "en-US-AndrewNeural", "en-US-ChristopherNeural"],
}

SCENE_TYPES = (
    "photo_split",
    "chart",
    "evidence",
    "prop_spotlight",
    "arrow",
    "hero_stat",
    "compare",
    "icon_card",
    "quote",
    "outro",
)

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


def _detect_scene_tts_lang(text: str, default: str = "zh") -> str:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text or ""))
    if cjk >= 4:
        return "zh"
    latin = len(re.findall(r"[A-Za-z]", text or ""))
    if latin >= 8:
        return "en"
    return default


def _sanitize_aspect(aspect: Optional[str]) -> str:
    return "9:16" if str(aspect or "").strip() == "9:16" else "16:9"


def _sanitize_sub_lang(sub_lang: Optional[str]) -> str:
    v = str(sub_lang or "").strip().lower()
    return v if v in ("bi", "zh", "en") else "bi"


def _sanitize_bonus_quotes(raw: Any, limit: int = 6) -> List[Dict[str, str]]:
    if not isinstance(raw, list):
        return []
    out: List[Dict[str, str]] = []
    seen = set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        quote_txt = re.sub(r"\s+", " ", str(item.get("quote") or item.get("text") or item.get("content") or "")).strip()[:240]
        if not quote_txt:
            continue
        dedup = quote_txt[:60].lower()
        if dedup in seen:
            continue
        seen.add(dedup)
        speaker = str(item.get("speaker") or item.get("name") or item.get("agent") or "Roundtable Agent").strip()[:36]
        role = str(item.get("role") or item.get("dept") or item.get("stance") or "").strip()[:48]
        source = str(item.get("source") or "Roundtable").strip()[:28]
        out.append({
            "speaker": speaker,
            "role": role,
            "source": source,
            "quote": quote_txt,
        })
        if len(out) >= limit:
            break
    return out


def _weave_bonus_quotes(
    sb: Dict[str, Any],
    bonus_quotes: List[Dict[str, str]],
    lang: str,
    sub_lang: str,
) -> Dict[str, Any]:
    """Ensure user-selected bonus quotes genuinely appear in the storyboard scenes."""
    if not bonus_quotes or not isinstance(sb, dict):
        return sb
    scenes = list(sb.get("scenes") or [])
    if not scenes:
        return sb

    joined = " ".join(
        f"{s.get('quote', '')} {s.get('narration', '')} {s.get('line1', '')} {s.get('line2', '')}"
        for s in scenes
    ).lower()

    missing = [q for q in bonus_quotes if q["quote"][:18].lower() not in joined]
    if not missing:
        sb["bonus_quotes"] = bonus_quotes
        return sb

    lead = missing[0]
    q_txt = lead["quote"]
    sp = lead["speaker"]
    role = lead["role"]
    if lang == "zh":
        narration = f"番外高光原话：来自{sp}的直击判断——{q_txt[:95]}"
        alt = f"Bonus roundtable quote from {sp}: {q_txt[:110]}" if sub_lang == "bi" else ""
        bonus_scene: Dict[str, Any] = {
            "chapter": "番外原话",
            "type": "evidence",
            "badge": "圆桌番外",
            "speaker": sp[:28],
            "role": (role or "圆桌参与者")[:36],
            "source": "圆桌精选",
            "quote": q_txt[:160],
            "highlight": q_txt[:18],
            "snapshot_tab": "discussion",
            "narration": narration[:380],
        }
    else:
        narration = f"Bonus roundtable quote from {sp}: {q_txt[:120]}"
        alt = f"圆桌番外原话（{sp}）：{q_txt[:95]}" if sub_lang == "bi" else ""
        bonus_scene = {
            "chapter": "Bonus Quote",
            "type": "evidence",
            "badge": "Roundtable",
            "speaker": sp[:28],
            "role": (role or "Roundtable Agent")[:36],
            "source": "Roundtable Pick",
            "quote": q_txt[:160],
            "highlight": q_txt[:24],
            "snapshot_tab": "discussion",
            "narration": narration[:380],
        }
    if alt:
        bonus_scene["subtitle_alt"] = alt[:380]

    # Insert right before outro (or append if no outro), respecting max 9 scenes
    outro_idx = next((i for i, s in enumerate(scenes) if s.get("type") == "outro"), len(scenes))
    if len(scenes) >= 9:
        ev_idx = next((i for i, s in enumerate(scenes) if s.get("type") == "evidence"), None)
        if ev_idx is not None:
            scenes[ev_idx] = bonus_scene
        else:
            scenes[max(0, outro_idx - 1)] = bonus_scene
    else:
        scenes.insert(outro_idx, bonus_scene)

    sb["scenes"] = scenes
    sb["bonus_quotes"] = bonus_quotes
    sb["estimated_duration_s"] = estimate_duration_s(scenes, lang)
    return sb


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

def _storyboard_sys(lang: str, sub_lang: str = "bi", aspect: str = "16:9") -> str:
    sub_lang = _sanitize_sub_lang(sub_lang)
    aspect = _sanitize_aspect(aspect)
    aspect_hint_zh = (
        "6. **9:16 竖屏 4.2 适配**：当前为 1080x1920 竖屏短视频，所有 `headline`/`title` 保持精炼短句（<=16字），口播严禁出现破折号 `—`。\n"
        if aspect == "9:16"
        else "6. **16:9 横屏 4.2 适配**：当前为 1280x720 编辑部宽屏布局，口播严禁出现破折号 `—`。\n"
    )
    aspect_hint_en = (
        "6. **9:16 Portrait 4.2 Framing**: Target is 1080x1920 vertical cinema — keep `headline`/`title` ultra-punchy (<=7 words) and NEVER use em-dashes `—` in spoken narration.\n"
        if aspect == "9:16"
        else "6. **16:9 Editorial 4.2 Framing**: Target is 1280x720 widescreen — NEVER use em-dashes `—` in spoken narration.\n"
    )
    if sub_lang == "bi":
        sub_hint_zh = (
            "7. **中英双语字幕（强制）**：每一幕除了中文 `narration`（口播与主字幕）外，必须提供对应的自然英文翻译字段 `subtitle_alt`（<=180字符），用于画面底部双语字幕同步展示。\n"
        )
        sub_hint_en = (
            "7. **Bilingual Dual-Line Captions (MANDATORY)**: For EVERY scene, alongside `narration`, you MUST include a natural paired Chinese translation in `subtitle_alt` (<=160 chars) for crisp dual-line bilingual subtitles.\n"
        )
    elif sub_lang == "zh":
        sub_hint_zh = "7. **纯中文字幕与口播**：所有 `narration` 与画面文字严格使用自然中文，不需要 `subtitle_alt`。\n"
        sub_hint_en = "7. **Chinese Only**: Output natural Chinese `narration` and on-screen copy; omit `subtitle_alt`.\n"
    else:
        sub_hint_zh = "7. **纯英文字幕与口播**：所有 `narration` 与画面文字严格使用自然英文，不需要 `subtitle_alt`。\n"
        sub_hint_en = "7. **English Only**: Output natural English `narration` and on-screen copy; omit `subtitle_alt`.\n"

    if lang == "zh":
        return (
            "你是一位顶级财经/深度杂志解说视频编导（类似 Vox / WSJ / 华尔街深度解读风格：视觉层次丰富、实景配图 + 动态数据图 + 荧光笔证据卡 + 3D 视觉道具交错，绝不做千篇一律的纯文字 PPT）。\n"
            "请把下面的模拟报告改编成一条 **约 1 分 30 秒（90 秒）** 的 6–7 幕解说脚本。\n\n"
            "严格要求：\n"
            "1. **新闻播报体 + 结果前置（绝不铺垫 15 秒、绝不说教）**：只用报告和访谈里的真实数字、原话和结论，严禁编造数字，严禁说「你应该…」「建议不要…」，让观众自己判断。报告里的英文动作代码（如 `bid_up`、`hold`、`wait`）必须翻译成自然中文。\n"
            "2. **黄金 6 幕叙事 + 50–65 秒快节奏**：严格输出 **6 幕**（如有用户指定的番外原话可为 6–7 幕），总口播字数控制在 **230–285 个汉字**（每幕只讲 1 个核心信息点，约 36–50 字，最后一幕 Verdict 约 20–32 字）：\n"
            "   - 第 1 幕 `chapter`: `Hook`（`photo_split` 或 `hero_stat`）— 前 3 秒直接砸「冲突 + 反直觉结果大数字」，可选 `concept_prompt`（无字暗金隐喻）或 `photo_query`\n"
            "   - 第 2 幕 `chapter`: `Agents`（`icon_card` 或 `prop_spotlight`，加 `snapshot_tab`: `agents`）— 亮出真实 Agents 矩阵立住可信度 + 抛出第一道现实阻力\n"
            "   - 第 3 幕 `chapter`: `Ledger`（`hero_stat` 或 `compare`）— 摊开硬核账本：C 位巨型数字 + 2–3 条核心财务/比例指标\n"
            "   - 第 4 幕 `chapter`: `Burn`（`chart`，加 `snapshot_tab`: `report`）— 动态生长数据图 + 官方 Report 实证截图\n"
            "   - 第 5 幕 `chapter`: `Voices`（`evidence`，加 `snapshot_tab`: `discussion`）— 展示 Discussion 真实发言池，挑最锋利的一句角色原话放大\n"
            "   - 第 6 幕 `chapter`: `Verdict`（`outro`）— 一句可转发金句收尾 + 强制标注「模拟推演，并非预测 · Simulation, not a prediction.」\n"
            "3. **可用画面类型**：\n"
            "   - `photo_split`：实景摄影/概念图分屏，字段 `kicker`(<=12字)、`headline`(<=18字)、`sub`(<=36字)、`photo_query`(2个简单英文名词)、可选 `concept_prompt`(英文极简暗金无字隐喻)\n"
            "   - `chart`：动态生长数据图，字段 `title`(<=22字)、`sub`(<=32字)、`chart`: `{kind:'bar'|'hbar'|'line', unit, bars:[{label,value,display?}] 或 x:[...], series:[{name,values:[...]}]}`、`snapshot_tab`: `report`\n"
            "   - `evidence`：真实角色原话证据卡，字段 `speaker`、`role`(<=16字)、`source`、`quote`(<=72字)、`highlight`(6–16字)、`snapshot_tab`: `discussion`\n"
            "   - `prop_spotlight`：立体视觉锚点 + 要点，字段 `kicker`、`headline`、`bullets`(2–3条)、`prop_prompt`(英文单个物体)、可选 `snapshot_tab`\n"
            "   - `hero_stat`：巨型核心数字，字段 `kicker`、`stat`、`sub`、可选 `photo_query`/`concept_prompt`\n"
            "   - `compare`：左右双方案对比卡，字段 `title`、`left`:{label,value,sub,win}、`right`:{label,value,sub,win}\n"
            "   - `icon_card`：关键机制卡，字段 `icon`(coins|shield|users|chart|clock|target)、`title`、`sub`、`keyword`、可选 `snapshot_tab`\n"
            "   - `outro`：品牌金句收尾幕，字段 `brand`、`slogan`(一句锋利可转发金句)、`disclaimer`\n"
            "4. `photo_query`、`concept_prompt` 和 `prop_prompt` 必须写简短精准的英文视觉词；`concept_prompt` 全片最多 1–2 幕，且严禁包含文字/数字。\n"
            "5. 只输出严格合法的 JSON，不要任何多余文字。\n"
            f"{aspect_hint_zh}"
            f"{sub_hint_zh}\n"
            "JSON 结构：\n"
            "{\n"
            '  "title": "极窄单变量标题（<=22字）",\n'
            '  "brand": "Loka World",\n'
            '  "slogan": "在行动前先看清未来",\n'
            '  "scenes": [ { "chapter": "Hook", "type": "...", "badge": "模型模拟", "narration": "...", "subtitle_alt": "...", ... } ]\n'
            "}"
        )
    return (
        "You are an elite Loka World 3.0 data-journalism short-video producer (WSJ / Economist black-gold empirical style).\n"
        "Turn the simulation report into a **tight 50–65 second** narrated script of **6–7 scenes**.\n\n"
        "STRICT 3.0 RULES:\n"
        "1. **News-anchor tone, NEVER preach**: State hard numbers and real agent quotes objectively. NEVER say 'You should...' or 'Don't...'.\n"
        "2. **One Idea Per Scene (20–35 English words per scene, 135–175 words total)** across the golden acts:\n"
        "   - Act 1 `chapter`: `Hook` (`photo_split` or `hero_stat`) — Lead with conflict + counter-intuitive result in the first 3 seconds! Optional `concept_prompt` (minimalist dark-gold metaphor, NO text) or `photo_query`.\n"
        "   - Act 2 `chapter`: `Agents` (`icon_card` or `prop_spotlight`, `snapshot_tab`: `agents`) — Show the real Loka World Agents matrix for credibility + introduce the first real-world friction.\n"
        "   - Act 3 `chapter`: `Ledger` (`hero_stat` or `compare`) — Giant rolling hero number + 2–3 key financial/ratio ledger rows.\n"
        "   - Act 4 `chapter`: `Burn` (`chart`, `snapshot_tab`: `report`) — Animated SVG trajectory/bar chart + real Loka World Report evidence snapshot.\n"
        "   - Act 5 `chapter`: `Voices` (`evidence`, `snapshot_tab`: `discussion`) — Real Discussion pool + amplify the single sharpest agent quote.\n"
        "   - Act 6 `chapter`: `Verdict` (`outro`) — One shareable punchline sentence + mandatory `Simulation, not a prediction.` disclaimer.\n"
        "3. Supported scene types & fields:\n"
        "   - `photo_split`: `kicker`, `headline`, `sub`, `photo_query` (2–3 concrete photo words), optional `concept_prompt`\n"
        "   - `chart`: `title`, `sub`, `chart`: `{kind:'bar'|'hbar'|'line', unit, bars:[{label,value,display?}] OR x:[...], series:[{name,values:[...]}]}`, `snapshot_tab`: `report`\n"
        "   - `evidence`: `speaker`, `role`, `source`, `quote`, `highlight`, `snapshot_tab`: `discussion`\n"
        "   - `prop_spotlight`: `kicker`, `headline`, `bullets` (2–3), `prop_prompt`, optional `snapshot_tab`\n"
        "   - `hero_stat`: `kicker`, `stat`, `sub`, optional `photo_query` / `concept_prompt`\n"
        "   - `compare`: `title`, `left`:{label,value,sub,win}, `right`:{label,value,sub,win}\n"
        "   - `icon_card`: `icon` (coins|shield|users|chart|clock|target), `title`, `sub`, `keyword`, optional `snapshot_tab`\n"
        "   - `outro`: `brand`, `slogan` (one crisp shareable punchline), `disclaimer` ('Simulation, not a prediction.')\n"
        "4. Use `concept_prompt` on at most 1–2 scenes (strictly NO text or numbers in imagery).\n"
        "5. Return ONLY valid JSON: {\"title\": \"...\", \"brand\": \"Loka World\", \"slogan\": \"...\", \"scenes\": [...]}\n"
        f"{aspect_hint_en}"
        f"{sub_hint_en}"
    )


def _sanitize_chart_spec(raw_chart: Any, fallback_title: str = "") -> Optional[Dict[str, Any]]:
    if not isinstance(raw_chart, dict):
        return None
    norm = normalize_exhibit_for_video(raw_chart)
    if norm:
        if not norm.get("title") and fallback_title:
            norm["title"] = fallback_title[:48]
        kind = str(raw_chart.get("kind") or norm.get("kind") or "bar").strip().lower()
        if kind in ("bar", "hbar", "line"):
            if kind == "line" and norm.get("series"):
                norm["kind"] = "line"
            elif kind in ("bar", "hbar") and norm.get("bars"):
                norm["kind"] = kind
        return norm
    return None


def sanitize_storyboard(obj: Any, fallback_title: str = "Loka Analysis Report",
                        lang: Optional[str] = None,
                        fallback_theme: Optional[str] = None,
                        aspect: Optional[str] = None,
                        sub_lang: Optional[str] = None) -> Optional[Dict[str, Any]]:
    if not isinstance(obj, dict) or not isinstance(obj.get("scenes"), list):
        return None
    detected_lang = lang or obj.get("lang") or _detect_lang(
        str(obj.get("title") or "") + " " + " ".join(str(s.get("narration") or s.get("voiceover") or "") for s in obj["scenes"] if isinstance(s, dict))
    )
    icons = {"coins", "shield", "users", "chart", "clock", "target"}
    scenes: List[Dict[str, Any]] = []
    for idx, raw in enumerate(obj["scenes"][:9]):
        if not isinstance(raw, dict):
            continue
        stype = str(raw.get("type") or "").strip().lower()
        if stype not in SCENE_TYPES:
            stype = "quote"
        narration = re.sub(r"\s+", " ", str(raw.get("narration") or raw.get("voiceover") or "")).strip()
        if not narration:
            continue
        chapter = str(raw.get("chapter") or (f"第{idx + 1}幕" if detected_lang == "zh" else f"Part {idx + 1}")).strip()[:14]
        badge = str(raw.get("badge") or ("模型模拟" if detected_lang == "zh" else "Simulation")).strip()[:16]
        sc: Dict[str, Any] = {
            "chapter": chapter,
            "type": stype,
            "badge": badge,
            "narration": narration[:380],
        }
        sub_alt = re.sub(r"\s+", " ", str(raw.get("subtitle_alt") or "")).strip()[:380]
        if sub_alt:
            sc["subtitle_alt"] = sub_alt
        photo_q = str(raw.get("photo_query") or "").strip()[:80]
        if photo_q:
            sc["photo_query"] = photo_q
        prop_p = str(raw.get("prop_prompt") or "").strip()[:120]
        if prop_p:
            sc["prop_prompt"] = prop_p
        concept_p = str(raw.get("concept_prompt") or "").strip()[:140]
        if concept_p:
            sc["concept_prompt"] = concept_p
        snap_tab = str(raw.get("snapshot_tab") or "").strip().lower()
        if snap_tab in ("agents", "report", "discussion"):
            sc["snapshot_tab"] = snap_tab

        if stype == "photo_split":
            sc["kicker"] = str(raw.get("kicker") or chapter).strip()[:28]
            sc["headline"] = str(raw.get("headline") or raw.get("title") or fallback_title).strip()[:42]
            sc["sub"] = str(raw.get("sub") or "").strip()[:90]
            align = str(raw.get("align") or "left").strip().lower()
            sc["align"] = align if align in ("left", "right") else "left"
            if not sc.get("photo_query"):
                sc["photo_query"] = "modern city architecture minimal"
        elif stype == "chart":
            sc["title"] = str(raw.get("title") or chapter).strip()[:48]
            sc["sub"] = str(raw.get("sub") or "").strip()[:80]
            ch = _sanitize_chart_spec(raw.get("chart") or raw, sc["title"])
            if ch:
                sc["chart"] = ch
            else:
                # Degrade cleanly to icon_card if no valid chart data was supplied
                sc["type"] = "icon_card"
                sc["icon"] = "chart"
                sc["keyword"] = chapter[:12]
        elif stype == "evidence":
            sc["speaker"] = str(raw.get("speaker") or ("模拟受访者" if detected_lang == "zh" else "Simulated Respondent")).strip()[:28]
            sc["role"] = str(raw.get("role") or "").strip()[:36]
            sc["source"] = str(raw.get("source") or ("模拟访谈" if detected_lang == "zh" else "Simulation Transcript")).strip()[:24]
            sc["quote"] = str(raw.get("quote") or raw.get("sub") or narration[:90]).strip()[:160]
            sc["highlight"] = str(raw.get("highlight") or "").strip()[:48]
        elif stype == "prop_spotlight":
            sc["kicker"] = str(raw.get("kicker") or chapter).strip()[:28]
            sc["headline"] = str(raw.get("headline") or raw.get("title") or chapter).strip()[:40]
            raw_b = raw.get("bullets")
            bullets: List[str] = []
            if isinstance(raw_b, list):
                for item in raw_b[:3]:
                    t = str(item or "").strip()[:46]
                    if t:
                        bullets.append(t)
            elif isinstance(raw_b, str) and raw_b.strip():
                bullets = [x.strip()[:46] for x in re.split(r"[\n;；|]+", raw_b) if x.strip()][:3]
            sc["bullets"] = bullets
            if not sc.get("prop_prompt"):
                sc["prop_prompt"] = "minimalist brass compass and stacked coins"
        elif stype == "arrow":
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
    theme = str(obj.get("theme") or fallback_theme or DEFAULT_THEME).strip().lower()
    if theme not in PALETTES:
        theme = fallback_theme if fallback_theme in PALETTES else DEFAULT_THEME
    mode = str(obj.get("mode") or "director").strip().lower()
    if mode not in ("director", "editorial"):
        mode = "director"
    final_aspect = _sanitize_aspect(aspect if aspect is not None else obj.get("aspect"))
    raw_sub = sub_lang if sub_lang is not None else obj.get("sub_lang")
    final_sub_lang = _sanitize_sub_lang(raw_sub) if raw_sub is not None else _sanitize_sub_lang(detected_lang if detected_lang in ("zh", "en") else "bi")
    bonus_q = _sanitize_bonus_quotes(obj.get("bonus_quotes"))
    out: Dict[str, Any] = {
        "title": str(obj.get("title") or fallback_title).strip()[:60],
        "brand": str(obj.get("brand") or "Loka World").strip()[:30],
        "slogan": str(obj.get("slogan") or (
            "在行动前先看清未来" if detected_lang == "zh" else "Simulation, not a prediction."
        )).strip()[:48],
        "lang": detected_lang,
        "sub_lang": final_sub_lang,
        "tone": str(obj.get("tone") or "rational").strip()[:24],
        "theme": theme,
        "mode": mode,
        "engine": str(obj.get("engine") or EDITORIAL_42_ENGINE).strip()[:24],
        "aspect": final_aspect,
        "target_duration_s": TARGET_DURATION_S,
        "estimated_duration_s": estimate_duration_s(scenes, detected_lang),
        "scenes": scenes,
    }
    if bonus_q:
        out["bonus_quotes"] = bonus_q
    return out


def _fallback_storyboard(
    report_md: str,
    title: str,
    lang: str,
    *,
    exhibits: Optional[List[Dict[str, Any]]] = None,
    quotes: Optional[List[Dict[str, str]]] = None,
    aspect: str = "16:9",
    sub_lang: str = "bi",
    bonus_quotes: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    aspect = _sanitize_aspect(aspect)
    sub_lang = _sanitize_sub_lang(sub_lang)
    clean_bonus = _sanitize_bonus_quotes(bonus_quotes)
    merged_quotes = clean_bonus + list(quotes or [])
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
    first_chart = None
    for ex in (exhibits or []):
        first_chart = normalize_exhibit_for_video(ex)
        if first_chart:
            break
    first_q = (merged_quotes or [None])[0]
    theme = pick_default_theme(title, report_md)

    if lang == "zh":
        chart_scene = (
            {
                "chapter": "数据图表", "type": "chart", "badge": "量化结果",
                "title": first_chart.get("title") or "核心指标对比",
                "sub": b(1, b(0, title))[:56],
                "chart": first_chart,
                "narration": f"把模拟数据摊开来看：{b(1, b(0, title))}。图表把不同路径的真实差距清楚地摆在了台面上。",
                **({"subtitle_alt": "Looking at the quantified simulation metrics across paths."} if sub_lang == "bi" else {}),
            }
            if first_chart
            else {
                "chapter": "关键对比", "type": "icon_card", "badge": "模型模拟",
                "icon": "coins", "title": "方案之间的真实差距", "sub": b(1, b(0, title))[:50], "keyword": "量化差距",
                "narration": f"进一步拆开看：{b(1, b(0, title))}。把隐性成本算进去之后，差距会比表面上更清楚。",
                **({"subtitle_alt": "Once hidden costs are included, the gap between paths becomes clear."} if sub_lang == "bi" else {}),
            }
        )
        ev_scene = {
            "chapter": "一线声音", "type": "evidence", "badge": "模拟原话",
            "speaker": (first_q or {}).get("speaker") or "关键受访者",
            "role": (first_q or {}).get("role") or "模拟参与主体",
            "source": (first_q or {}).get("source") or "模拟访谈",
            "quote": (first_q or {}).get("quote") or b(2, "真正改变结果的往往不是平均值，而是最坏情景下的现金流与现实阻力。"),
            "highlight": ((first_q or {}).get("quote") or b(2, "现实阻力"))[:14],
            "narration": f"在多轮推演与访谈里，参与者的真实反馈很直接：{(first_q or {}).get('quote') or b(2, '需要提前预留安全垫')}。",
            **({"subtitle_alt": f"Direct quote from {(first_q or {}).get('speaker') or 'key participant'} inside the simulation."} if sub_lang == "bi" else {}),
        }
        scenes = [
            {"chapter": "核心问题", "type": "photo_split", "badge": "模型模拟",
             "kicker": "LOKA 深度推演", "headline": title[:26], "sub": b(0, "用多智能体模拟把每条路的真实账本摊开来看")[:60],
             "photo_query": "modern city skyline architecture", "align": "left",
             "narration": f"面对{title}，靠直觉做决定往往容易忽略长期代价。我们用多智能体与多轮模拟，把每条路的真实账本摊开来看。",
             **({"subtitle_alt": f"Multi-agent simulation unpacking the real ledger behind {title[:48]}."} if sub_lang == "bi" else {})},
            chart_scene,
            ev_scene,
            {"chapter": "关键变量", "type": "prop_spotlight", "badge": "现实摩擦",
             "kicker": "决策杠杆", "headline": "决定胜负的关键变量",
             "bullets": [b(0, "先看底线与现金流缓冲")[:30], b(2, "关注隐性成本与执行摩擦")[:30]],
             "prop_prompt": "minimalist brass balance scale and stacked coins",
             "photo_query": "business desk notebook strategy",
             "narration": f"回到核心机制：{b(0, title)}。提前把关键变量和下行缓冲算清楚，比事后补救有效得多。",
             **({"subtitle_alt": "Core levers: quantify downside buffers and execution friction early."} if sub_lang == "bi" else {})},
            {"chapter": "行动清单", "type": "quote", "badge": "行动建议",
             "line1": "做决定前先核实关键假设", "line2": "把不确定变成可验证的数字", "highlight": "可验证的数字",
             "narration": f"所以在拍板之前，建议优先核实：{b(3, '最关键的金额、时间和外部承诺')}。把关键变量落到实处再行动。",
             **({"subtitle_alt": "Verify key assumptions first and turn uncertainty into testable numbers."} if sub_lang == "bi" else {})},
            {"chapter": "结语", "type": "outro", "badge": "Loka World",
             "brand": "Loka World", "slogan": "在行动前先看清未来",
             "disclaimer": "本片模拟数据由模型推断，非现实统计；内容由AI辅助生成，不构成任何建议",
             "narration": "世界从不奖励盲目冲动，只奖励清醒的判断力。这里是 Loka World，在行动前先看清未来。",
             **({"subtitle_alt": "Loka World — Simulation, not a prediction."} if sub_lang == "bi" else {})},
        ]
    else:
        chart_scene = (
            {
                "chapter": "The Data", "type": "chart", "badge": "Data",
                "title": first_chart.get("title") or "Key Simulation Metrics",
                "sub": b(1, b(0, title))[:64],
                "chart": first_chart,
                "narration": f"Looking directly at the simulation chart: {b(1, b(0, title))}. The gap becomes unmistakable once quantified.",
                **({"subtitle_alt": "直接看模拟数据图表：不同路径的真实差距一目了然。"} if sub_lang == "bi" else {}),
            }
            if first_chart
            else {
                "chapter": "Comparison", "type": "icon_card", "badge": "Simulation",
                "icon": "coins", "title": "How the paths diverge", "sub": b(1, b(0, title))[:60], "keyword": "The Gap",
                "narration": f"Looking closer at the numbers: {b(1, b(0, title))}. Once hidden costs are included, the gap becomes much clearer.",
                **({"subtitle_alt": "把隐性成本算进去之后，不同方案的差距更加清晰。"} if sub_lang == "bi" else {}),
            }
        )
        ev_scene = {
            "chapter": "Evidence", "type": "evidence", "badge": "Transcript",
            "speaker": (first_q or {}).get("speaker") or "Key Participant",
            "role": (first_q or {}).get("role") or "Simulated Agent",
            "source": (first_q or {}).get("source") or "Simulation",
            "quote": (first_q or {}).get("quote") or b(2, "What reverses decisions is rarely the median—it is the downside tail."),
            "highlight": ((first_q or {}).get("quote") or "downside tail")[:22],
            "narration": f"Inside the simulation transcript, one signal stood out: {(first_q or {}).get('quote') or b(2, 'build a real buffer before committing')}.",
            **({"subtitle_alt": "多轮推演访谈中的真实一线声音。"} if sub_lang == "bi" else {}),
        }
        scenes = [
            {"chapter": "The Choice", "type": "photo_split", "badge": "Simulation",
             "kicker": "LOKA EXPLAINER", "headline": title[:38], "sub": b(0, "Testing every path before you commit")[:70],
             "photo_query": "modern city architecture aerial", "align": "left",
             "narration": f"When facing {title}, intuition alone hides long-term trade-offs. We ran multi-agent simulations to see how each path actually plays out.",
             **({"subtitle_alt": "用多智能体模拟提前看清每条决策路径的真实权衡。"} if sub_lang == "bi" else {})},
            chart_scene,
            ev_scene,
            {"chapter": "Key Levers", "type": "prop_spotlight", "badge": "Mechanics",
             "kicker": "CORE DRIVERS", "headline": "What actually moves the needle",
             "bullets": [b(0, "Check downside buffer first")[:38], b(2, "Account for hidden friction")[:38]],
             "prop_prompt": "minimalist brass balance scale and coins",
             "photo_query": "editorial desk notebook analysis",
             "narration": f"Start with the core mechanics: {b(0, title)}. Quantifying the leverage points upfront beats reacting late.",
             **({"subtitle_alt": "先算清核心杠杆与下行安全垫，远胜事后补救。"} if sub_lang == "bi" else {})},
            {"chapter": "Verify First", "type": "quote", "badge": "Next Steps",
             "line1": "Verify the key assumptions first", "line2": "Turn guesswork into real numbers", "highlight": "real numbers",
             "narration": f"Before you commit, verify the highest-leverage assumptions: {b(3, 'confirm actual quotes, timelines, and commitments')}.",
             **({"subtitle_alt": "拍板前先核实最关键的假设，把猜测变成可验证数字。"} if sub_lang == "bi" else {})},
            {"chapter": "Closing", "type": "outro", "badge": "Loka World",
             "brand": "Loka World", "slogan": "Test every decision before you commit",
             "disclaimer": "Simulated outcomes are model-based estimates, not financial or legal advice.",
             "narration": "Good decisions come from seeing the mechanics before you commit. This is Loka World.",
             **({"subtitle_alt": "Loka World — 模拟推演，并非预测。"} if sub_lang == "bi" else {})},
        ]
    sb = sanitize_storyboard(
        {"title": title[:60], "theme": theme, "scenes": scenes, "aspect": aspect, "sub_lang": sub_lang, "bonus_quotes": clean_bonus},
        title,
        lang,
        fallback_theme=theme,
        aspect=aspect,
        sub_lang=sub_lang,
    )
    return sb


def generate_storyboard(
    report_md: str,
    complete_fn: Optional[CompleteFn] = None,
    *,
    project_dir: Optional[Path] = None,
    aspect: str = "16:9",
    sub_lang: str = "bi",
    bonus_quotes: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    aspect = _sanitize_aspect(aspect)
    sub_lang = _sanitize_sub_lang(sub_lang)
    clean_bonus = _sanitize_bonus_quotes(bonus_quotes)
    core_md, exhibits, title = _clean_report_for_script(report_md)
    if sub_lang == "zh":
        lang = "zh"
    elif sub_lang == "en":
        lang = "en"
    else:
        lang = _detect_lang(core_md or title)
    default_theme = pick_default_theme(title, core_md)
    norm_charts = [c for c in (normalize_exhibit_for_video(ex) for ex in exhibits) if c]
    quotes = extract_discussion_quotes(project_dir, limit=6) if project_dir else []

    if complete_fn is None:
        try:
            from .llm_adapter import complete as _c
            complete_fn = lambda s, u: _c(s, u, temperature=0.38, max_tokens=3200)  # noqa: E731
        except Exception:
            complete_fn = None
    if complete_fn is not None:
        user = f"REPORT TITLE: {title}\nASPECT: {aspect}\nSUBTITLE_MODE: {sub_lang}\n\nREPORT CONTENT:\n{core_md}"
        if norm_charts:
            user += "\n\nNORMALIZED CHART DATA (use directly in a `chart` scene):\n" + json.dumps(norm_charts[:3], ensure_ascii=False)
        elif exhibits:
            user += "\n\nCHART DATA:\n" + json.dumps(exhibits[:3], ensure_ascii=False)
        if clean_bonus:
            user += (
                "\n\nUSER-SELECTED BONUS ROUNDTABLE QUOTES (MUST weave these sharpest quotes verbatim into the `evidence` scene or a dedicated bonus quote scene before `outro`):\n"
                + json.dumps(clean_bonus, ensure_ascii=False)
            )
        if quotes:
            user += "\n\nREAL SIMULATION QUOTES (use verbatim in an `evidence` scene):\n" + json.dumps(quotes[:5], ensure_ascii=False)
        try:
            raw = complete_fn(_storyboard_sys(lang, sub_lang=sub_lang, aspect=aspect), user)
            m = _JSON_RE.search(raw or "")
            if m:
                parsed = json.loads(m.group(0))
                parsed["aspect"] = aspect
                parsed["sub_lang"] = sub_lang
                if clean_bonus:
                    parsed["bonus_quotes"] = clean_bonus
                sb = sanitize_storyboard(parsed, title, lang, fallback_theme=default_theme, aspect=aspect, sub_lang=sub_lang)
                if sb and len(sb["scenes"]) >= 3:
                    return _weave_bonus_quotes(sb, clean_bonus, lang, sub_lang)
        except Exception as e:
            logger.warning(f"report_video: storyboard LLM failed, using fallback: {e}")
    fb = _fallback_storyboard(
        core_md, title, lang,
        exhibits=exhibits, quotes=quotes,
        aspect=aspect, sub_lang=sub_lang, bonus_quotes=clean_bonus,
    )
    return _weave_bonus_quotes(fb, clean_bonus, lang, sub_lang)


def _current_artifact(project_dir: Path, path: Path) -> bool:
    """A new verdict invalidates both the derived storyboard and rendered movie."""
    verdict = project_dir / "05f_verdict.json"
    try:
        return path.is_file() and (not verdict.is_file() or path.stat().st_mtime_ns >= verdict.stat().st_mtime_ns)
    except OSError:
        return False


def load_saved_script(project_dir: Path) -> Optional[Dict[str, Any]]:
    p = project_dir / SCRIPT_FILENAME
    if not _current_artifact(project_dir, p):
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


def ensure_script(
    project_dir: Path,
    *,
    force: bool = False,
    complete_fn: Optional[CompleteFn] = None,
    aspect: str = "16:9",
    sub_lang: str = "bi",
    bonus_quotes: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    req_aspect = _sanitize_aspect(aspect)
    req_sub_lang = _sanitize_sub_lang(sub_lang)
    clean_bonus = _sanitize_bonus_quotes(bonus_quotes)

    if not force:
        saved = load_saved_script(project_dir)
        if saved:
            saved_aspect = _sanitize_aspect(saved.get("aspect"))
            saved_sub = _sanitize_sub_lang(saved.get("sub_lang") or saved.get("lang") or "zh")
            saved_bonus = _sanitize_bonus_quotes(saved.get("bonus_quotes"))
            bonus_matches = (not clean_bonus) or (saved_bonus == clean_bonus)
            if saved_sub == req_sub_lang and bonus_matches:
                if saved_aspect == req_aspect:
                    return saved
                # Only aspect changed — update cleanly without extra LLM roundtrip
                saved["aspect"] = req_aspect
                return save_script(project_dir, saved)
            # sub_lang or bonus_quotes changed — regenerate below
    report_path = project_dir / "05c_report.md"
    verdict_path = project_dir / "05f_verdict.json"
    if not report_path.exists() and not verdict_path.exists():
        raise FileNotFoundError("05c_report.md not found")
    if complete_fn is None:
        sb = build_42_storyboard(
            project_dir,
            aspect=req_aspect,
            sub_lang=req_sub_lang,
            bonus_quotes=clean_bonus,
        )
        return save_script(project_dir, sb)
    sb = generate_storyboard(
        report_path.read_text(encoding="utf-8"),
        complete_fn=complete_fn,
        project_dir=project_dir,
        aspect=req_aspect,
        sub_lang=req_sub_lang,
        bonus_quotes=clean_bonus,
    )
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
    aspect: Optional[str] = None,
    sub_lang: Optional[str] = None,
    bonus_quotes: Optional[List[Dict[str, Any]]] = None,
    project_dir: Optional[Path] = None,
    complete_fn: Optional[CompleteFn] = None,
) -> Dict[str, Any]:
    """Rewrite an existing storyboard according to a tone preset and/or user instruction."""
    core_md, exhibits, title = _clean_report_for_script(report_md)
    keep_aspect = _sanitize_aspect(aspect if aspect is not None else storyboard.get("aspect"))
    keep_sub_lang = _sanitize_sub_lang(sub_lang if sub_lang is not None else (storyboard.get("sub_lang") or "bi"))
    clean_bonus = _sanitize_bonus_quotes(bonus_quotes if bonus_quotes is not None else storyboard.get("bonus_quotes"))
    lang = "zh" if keep_sub_lang == "zh" else ("en" if keep_sub_lang == "en" else (storyboard.get("lang") or _detect_lang(core_md or title)))
    keep_theme = storyboard.get("theme") or pick_default_theme(title, core_md)
    tone_key = str(tone or storyboard.get("tone") or "rational").strip().lower()
    if tone_key not in TONE_PROMPTS:
        tone_key = "rational"
    tone_desc = TONE_PROMPTS[tone_key]["zh" if lang == "zh" else "en"]
    instr = str(instruction or "").strip()[:500]
    quotes = extract_discussion_quotes(project_dir, limit=5) if project_dir else []

    if complete_fn is None:
        try:
            from .llm_adapter import complete as _c
            complete_fn = lambda s, u: _c(s, u, temperature=0.45, max_tokens=3200)  # noqa: E731
        except Exception:
            complete_fn = None

    if complete_fn is not None:
        sys_prompt = _storyboard_sys(lang, sub_lang=keep_sub_lang, aspect=keep_aspect) + (
            "\n\nRewrite rules:\n"
            "- Keep all numbers strictly grounded in the original report.\n"
            "- Apply the requested tone and user rewrite instruction across the narration and on-screen copy.\n"
            "- Preserve visual variety (photo_split, chart, evidence, prop_spotlight) and keep 6-7 scenes (~90s) ending with `outro`."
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
        if clean_bonus:
            user_prompt += "\n\nUSER-SELECTED BONUS QUOTES:\n" + json.dumps(clean_bonus, ensure_ascii=False)
        if quotes:
            user_prompt += "\n\nREAL SIMULATION QUOTES:\n" + json.dumps(quotes[:4], ensure_ascii=False)
        try:
            raw = complete_fn(sys_prompt, user_prompt)
            m = _JSON_RE.search(raw or "")
            if m:
                parsed = json.loads(m.group(0))
                parsed["tone"] = tone_key
                parsed["theme"] = keep_theme
                parsed["aspect"] = keep_aspect
                parsed["sub_lang"] = keep_sub_lang
                if clean_bonus:
                    parsed["bonus_quotes"] = clean_bonus
                sb = sanitize_storyboard(parsed, title, lang, fallback_theme=keep_theme, aspect=keep_aspect, sub_lang=keep_sub_lang)
                if sb and len(sb["scenes"]) >= 3:
                    return _weave_bonus_quotes(sb, clean_bonus, lang, keep_sub_lang)
        except Exception as e:
            logger.warning(f"report_video: rewrite LLM failed, keeping previous storyboard: {e}")

    fallback = sanitize_storyboard(
        {**storyboard, "tone": tone_key, "theme": keep_theme, "aspect": keep_aspect, "sub_lang": keep_sub_lang, "bonus_quotes": clean_bonus},
        title, lang, fallback_theme=keep_theme, aspect=keep_aspect, sub_lang=keep_sub_lang,
    )
    return _weave_bonus_quotes(
        fallback or _fallback_storyboard(core_md, title, lang, exhibits=exhibits, quotes=quotes, aspect=keep_aspect, sub_lang=keep_sub_lang, bonus_quotes=clean_bonus),
        clean_bonus, lang, keep_sub_lang,
    )


def rewrite_script(
    project_dir: Path,
    *,
    instruction: str = "",
    tone: str = "",
    aspect: Optional[str] = None,
    sub_lang: Optional[str] = None,
    bonus_quotes: Optional[List[Dict[str, Any]]] = None,
    storyboard: Optional[Dict[str, Any]] = None,
    complete_fn: Optional[CompleteFn] = None,
) -> Dict[str, Any]:
    report_path = project_dir / "05c_report.md"
    if not report_path.exists():
        raise FileNotFoundError("05c_report.md not found")
    report_md = report_path.read_text(encoding="utf-8")
    base = sanitize_storyboard(storyboard) if isinstance(storyboard, dict) else None
    if base is None:
        base = load_saved_script(project_dir) or generate_storyboard(
            report_md,
            complete_fn=complete_fn,
            project_dir=project_dir,
            aspect=_sanitize_aspect(aspect),
            sub_lang=_sanitize_sub_lang(sub_lang),
            bonus_quotes=bonus_quotes,
        )
    rewritten = rewrite_storyboard(
        report_md,
        base,
        instruction=instruction,
        tone=tone,
        aspect=aspect,
        sub_lang=sub_lang,
        bonus_quotes=bonus_quotes,
        project_dir=project_dir,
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
    """Loka World 3.0 edge-tts synthesis: brisk pacing (+20% EN / +14% ZH), 0.16s scene gap, 1.10s outro hold."""
    sub_lang = _sanitize_sub_lang(storyboard.get("sub_lang") or storyboard.get("lang") or "bi")
    default_lang = storyboard.get("lang") or "zh"

    def _scene_voice_lang(sc: Dict[str, Any]) -> str:
        if sub_lang == "en":
            return "en"
        if sub_lang == "zh":
            return "zh"
        return _detect_scene_tts_lang(str(sc.get("narration") or ""), default=default_lang if default_lang in ("zh", "en") else "zh")

    async def _run_all():
        results = []
        for idx, sc in enumerate(storyboard["scenes"]):
            sc_lang = _scene_voice_lang(sc)
            voices = list(DEFAULT_VOICES.get(sc_lang, DEFAULT_VOICES["zh"]))
            # 3.0 spec: crisp data-news pacing (+20% EN Andrew, +14% ZH)
            rate = "+14%" if sc_lang == "zh" else "+20%"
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
            results.append((mp3, cues, sc_lang))
        return results

    loop = asyncio.new_event_loop()
    try:
        scene_files = loop.run_until_complete(_run_all())
    finally:
        loop.close()

    raw_durs = [_probe_duration(mp3) for mp3, _, _ in scene_files]
    n_scenes = max(1, len(raw_durs))

    padded_wavs: List[Path] = []
    t_cursor = 0.0
    for idx, (sc, (mp3, cues, sc_lang), audio_dur) in enumerate(zip(storyboard["scenes"], scene_files, raw_durs)):
        is_last = idx == n_scenes - 1
        pad_s = OUTRO_HOLD_S if is_last else DEFAULT_SCENE_PAD_S
        scene_dur = round(max(2.2, audio_dur + pad_s), 3)
        sc["start_s"] = round(t_cursor, 3)
        sc["duration_s"] = scene_dur
        sc["end_s"] = round(t_cursor + scene_dur, 3)
        sc["audio_s"] = round(audio_dur, 3)
        sc["captions"] = _build_caption_chunks(sc["narration"], cues, audio_dur, sc_lang)
        alt_txt = str(sc.get("subtitle_alt") or "").strip()
        if sub_lang == "bi" and alt_txt:
            alt_lang = _detect_scene_tts_lang(alt_txt, default="en" if sc_lang == "zh" else "zh")
            sc["captions_alt"] = _build_caption_chunks(alt_txt, [], audio_dur, alt_lang)
        else:
            sc.pop("captions_alt", None)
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


# ─────────────────────────────────── Editorial Magazine 16:9 Template ──

_PLAYER_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="__LANG__">
<head>
<meta charset="utf-8" />
<style>
  :root {
__CSS_VARS__
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body {
    width: __W__px;
    height: __H__px;
    overflow: hidden;
    background: var(--bg);
    color: var(--text);
    font-family: "Noto Serif CJK SC", "Source Han Serif SC", "Songti SC", "STSong", Georgia, "Noto Sans CJK SC", "Microsoft YaHei", serif;
    -webkit-font-smoothing: antialiased;
  }
  .stage {
    position: relative;
    width: __W__px;
    height: __H__px;
    background: var(--bg-grad);
    padding: 26px 56px 92px 56px;
    display: flex;
    flex-direction: column;
    overflow: hidden;
  }
  /* Subtle editorial architectural grid */
  .grid-overlay {
    position: absolute;
    inset: 0;
    background-image:
      linear-gradient(to right, var(--grid-line) 1px, transparent 1px),
      linear-gradient(to bottom, var(--grid-line) 1px, transparent 1px);
    background-size: 64px 64px;
    pointer-events: none;
    z-index: 1;
  }
  /* Procedural tactile film grain / paper weave */
  .grain {
    position: absolute;
    inset: 0;
    opacity: var(--grain-opacity);
    pointer-events: none;
    z-index: 2;
    background-image: url("data:image/svg+xml,%3Csvg viewBox='0 0 200 200' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.85' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)' opacity='0.55'/%3E%3C/svg%3E");
  }
  /* Optional atmospheric photo layer with Ken Burns + editorial scrim */
  .bg-photo-wrap {
    position: absolute;
    inset: 0;
    z-index: 0;
    overflow: hidden;
    display: none;
  }
  .bg-photo-wrap.is-on { display: block; }
  .bg-photo-img {
    width: 100%;
    height: 100%;
    object-fit: cover;
    filter: saturate(0.55) contrast(1.06);
    transform-origin: center center;
  }
  .bg-photo-scrim {
    position: absolute;
    inset: 0;
    background: var(--scrim);
  }
  .vignette {
    position: absolute;
    inset: 0;
    background: radial-gradient(ellipse at center, transparent 56%, var(--vignette-edge) 100%);
    pointer-events: none;
    z-index: 3;
  }

  /* ── Minimal Cinema Edge Progress + Corner Marks (No PPT Header Chrome) ── */
  .header {
    position: absolute;
    top: 0;
    left: 0;
    right: 0;
    z-index: 14;
    pointer-events: none;
  }
  .brand-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 14px 28px 0 28px;
  }
  .brand-left {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .brand-name {
    font-family: "Inter", "Noto Sans CJK SC", sans-serif;
    font-size: 12px;
    font-weight: 800;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: var(--text-muted);
    opacity: 0.72;
  }
  .brand-slogan {
    display: none;
  }
  .brand-time {
    font-family: "Inter", "Noto Sans CJK SC", monospace;
    font-size: 11.5px;
    font-weight: 700;
    color: var(--accent);
    background: var(--surface-strong);
    border: 1px solid var(--border);
    padding: 3px 10px;
    border-radius: 999px;
    font-variant-numeric: tabular-nums;
  }
  .chapters {
    position: absolute;
    top: 0;
    left: 0;
    right: 0;
    display: flex;
    gap: 3px;
    width: 100%;
  }
  .ch-item {
    flex: 1;
    display: flex;
    flex-direction: column;
    min-width: 0;
  }
  .ch-label {
    display: none;
  }
  .ch-rail {
    height: 3.5px;
    width: 100%;
    background: var(--border);
    overflow: hidden;
  }
  .ch-fill {
    height: 100%;
    width: 0%;
    background: var(--accent);
    box-shadow: 0 0 8px var(--accent-glow);
  }

  /* ── Main Center Canvas ── */
  .canvas {
    position: relative;
    z-index: 6;
    flex: 1;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    min-height: 0;
    transform-origin: center center;
  }

  /* ── NEW 1: PHOTO_SPLIT (Full-Bleed Edge-to-Edge Editorial Split) ── */
  .ps-grid {
    position: absolute;
    inset: -26px -56px -92px -56px;
    width: __W__px;
    height: __H__px;
    display: grid;
    grid-template-columns: 1.08fr 0.92fr;
    gap: 0;
    align-items: stretch;
  }
  .ps-grid.is-right {
    grid-template-columns: 0.92fr 1.08fr;
  }
  .ps-photo-frame {
    position: relative;
    width: 100%;
    height: 100%;
    border-radius: 0;
    overflow: hidden;
    background: var(--surface);
  }
  .ps-copy {
    padding: 64px 56px 110px 52px;
    display: flex;
    flex-direction: column;
    justify-content: center;
    gap: 18px;
    position: relative;
  }
  .ps-photo-img {
    width: 100%;
    height: 100%;
    object-fit: cover;
    transform-origin: center center;
  }
  .ps-photo-fallback {
    width: 100%;
    height: 100%;
    padding: 34px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    background:
      radial-gradient(420px 300px at 85% 18%, var(--accent-soft), transparent 72%),
      linear-gradient(145deg, var(--surface-strong) 0%, var(--bg) 100%);
    position: relative;
    overflow: hidden;
  }
  .ps-fb-num {
    font-family: "Inter", sans-serif;
    font-size: 132px;
    font-weight: 900;
    line-height: 0.9;
    color: var(--accent);
    opacity: 0.18;
    letter-spacing: -0.04em;
  }
  .ps-fb-bars {
    display: flex;
    align-items: flex-end;
    gap: 12px;
    height: 120px;
  }
  .ps-fb-bars span {
    flex: 1;
    border-radius: 6px 6px 2px 2px;
    background: var(--accent);
    opacity: 0.82;
  }
  .ps-fb-tag {
    font-family: "Inter", "Noto Sans CJK SC", sans-serif;
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: var(--text-muted);
  }
  .ps-credit {
    position: absolute;
    right: 12px;
    bottom: 10px;
    font-family: "Inter", "Noto Sans CJK SC", sans-serif;
    font-size: 11px;
    color: rgba(255, 255, 255, 0.86);
    background: rgba(0, 0, 0, 0.54);
    padding: 3px 8px;
    border-radius: 4px;
  }
  .ps-copy {
    display: flex;
    flex-direction: column;
    gap: 16px;
    position: relative;
  }
  .ps-kicker {
    font-family: "Noto Sans CJK SC", "Inter", sans-serif;
    font-size: 14px;
    font-weight: 800;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: var(--accent);
  }
  .ps-rule {
    width: 56px;
    height: 3.5px;
    background: var(--accent);
    border-radius: 2px;
  }
  .ps-headline {
    font-size: 46px;
    font-weight: 900;
    line-height: 1.22;
    color: var(--text);
    letter-spacing: -0.01em;
  }
  .ps-sub {
    font-family: "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", sans-serif;
    font-size: 20px;
    line-height: 1.55;
    color: var(--text-muted);
  }
  .ps-prop-badge {
    position: absolute;
    right: -12px;
    bottom: -24px;
    width: 150px;
    height: 150px;
    object-fit: contain;
    filter: drop-shadow(0 18px 28px rgba(0, 0, 0, 0.32));
    pointer-events: none;
  }

  /* ── NEW 2: CHART (Animated SVG Data Visualization) ── */
  .ch-card {
    width: 100%;
    max-width: 1060px;
    padding: 28px 36px 24px 36px;
    border-radius: 18px;
    background: var(--surface-strong);
    border: 1px solid var(--border);
    box-shadow: 0 24px 56px rgba(0, 0, 0, 0.22);
    display: flex;
    flex-direction: column;
    gap: 14px;
  }
  .ch-head {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 16px;
  }
  .ch-title {
    font-size: 30px;
    font-weight: 900;
    color: var(--text);
    line-height: 1.2;
  }
  .ch-unit {
    font-family: "Inter", "Noto Sans CJK SC", sans-serif;
    font-size: 14px;
    font-weight: 700;
    color: var(--accent);
    background: var(--accent-soft);
    padding: 4px 11px;
    border-radius: 999px;
    white-space: nowrap;
  }
  .ch-sub {
    font-family: "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", sans-serif;
    font-size: 16px;
    color: var(--text-muted);
    margin-top: -6px;
  }
  .ch-svg-box {
    width: 100%;
    height: 330px;
  }
  .ch-svg-box svg {
    width: 100%;
    height: 100%;
    overflow: visible;
  }

  /* ── NEW 3: EVIDENCE (Snap-News Highlighter Clipping Card) ── */
  .ev-card {
    width: 100%;
    max-width: 960px;
    padding: 40px 48px 38px 48px;
    border-radius: 14px;
    background: var(--surface-strong);
    border: 1px solid var(--border);
    border-left: 6px solid var(--accent);
    box-shadow: 0 28px 64px rgba(0, 0, 0, 0.24);
    transform: rotate(-0.55deg);
    position: relative;
  }
  .ev-meta {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    margin-bottom: 22px;
    padding-bottom: 14px;
    border-bottom: 1px solid var(--border);
  }
  .ev-who {
    display: flex;
    align-items: center;
    gap: 14px;
  }
  .ev-avatar {
    width: 46px;
    height: 46px;
    border-radius: 50%;
    background: var(--accent-soft);
    border: 1.5px solid var(--accent);
    color: var(--accent);
    font-family: "Noto Sans CJK SC", sans-serif;
    font-size: 20px;
    font-weight: 900;
    display: flex;
    align-items: center;
    justify-content: center;
  }
  .ev-speaker {
    font-family: "Noto Sans CJK SC", sans-serif;
    font-size: 20px;
    font-weight: 800;
    color: var(--text);
  }
  .ev-role {
    font-family: "Noto Sans CJK SC", sans-serif;
    font-size: 14px;
    color: var(--text-muted);
    margin-top: 2px;
  }
  .ev-source {
    font-family: "Noto Sans CJK SC", "Inter", sans-serif;
    font-size: 13px;
    font-weight: 700;
    color: var(--accent);
    background: var(--accent-soft);
    padding: 5px 13px;
    border-radius: 999px;
    letter-spacing: 0.04em;
  }
  .ev-quote {
    font-size: 36px;
    font-weight: 800;
    line-height: 1.58;
    color: var(--text);
    letter-spacing: 0.01em;
  }
  .ev-hl {
    padding: 2px 6px;
    border-radius: 4px;
    background-image: linear-gradient(90deg, var(--hl-bg) 0%, var(--hl-bg) 100%);
    background-repeat: no-repeat;
    background-position: left center;
    background-size: 0% 100%;
    color: var(--text);
    box-decoration-break: clone;
    -webkit-box-decoration-break: clone;
  }

  /* ── NEW 4: PROP_SPOTLIGHT (2.5D Cutout 3D Prop + Editorial Copy) ── */
  .sp-grid {
    width: 100%;
    max-width: 1080px;
    display: grid;
    grid-template-columns: 1.15fr 0.85fr;
    gap: 40px;
    align-items: center;
  }
  .sp-copy {
    display: flex;
    flex-direction: column;
    gap: 16px;
  }
  .sp-bullets {
    list-style: none;
    display: flex;
    flex-direction: column;
    gap: 12px;
    margin-top: 6px;
  }
  .sp-bullets li {
    display: flex;
    align-items: flex-start;
    gap: 12px;
    font-family: "Noto Sans CJK SC", "PingFang SC", sans-serif;
    font-size: 21px;
    line-height: 1.45;
    color: var(--text);
  }
  .sp-dot {
    flex: 0 0 10px;
    height: 10px;
    border-radius: 50%;
    background: var(--accent);
    margin-top: 10px;
    box-shadow: 0 0 10px var(--accent-glow);
  }
  .sp-stage {
    position: relative;
    height: 410px;
    display: flex;
    align-items: center;
    justify-content: center;
  }
  .sp-halo {
    position: absolute;
    width: 310px;
    height: 310px;
    border-radius: 50%;
    background: radial-gradient(circle, var(--accent-soft) 0%, transparent 72%);
    border: 1px solid var(--border);
  }
  .sp-prop-img {
    position: relative;
    z-index: 2;
    max-width: 340px;
    max-height: 340px;
    object-fit: contain;
    filter: drop-shadow(0 28px 34px rgba(0, 0, 0, 0.36));
  }
  .sp-photo-fallback {
    position: relative;
    z-index: 2;
    width: 360px;
    height: 340px;
    border-radius: 20px;
    overflow: hidden;
    border: 1px solid var(--border);
    box-shadow: 0 24px 48px rgba(0, 0, 0, 0.32);
  }
  .sp-photo-fallback img {
    width: 100%;
    height: 100%;
    object-fit: cover;
  }

  /* ── 5. ARROW: [Left] ──→ [Right] ── */
  .arrow-row {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 34px;
    margin-bottom: 24px;
  }
  .glass-box {
    min-width: 280px;
    padding: 28px 42px;
    border-radius: 16px;
    background: var(--surface-strong);
    border: 1px solid var(--border);
    box-shadow: 0 22px 48px rgba(0, 0, 0, 0.22);
    text-align: center;
    font-size: 48px;
    font-weight: 900;
    color: var(--text);
    letter-spacing: 0.02em;
  }
  .glass-box.accent {
    border-color: var(--accent);
    color: var(--accent);
    background: var(--accent-soft);
  }
  .arrow-svg {
    width: 146px;
    height: 44px;
    filter: drop-shadow(0 0 10px var(--accent-glow));
  }
  .scene-sub {
    font-family: "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", sans-serif;
    font-size: 21px;
    color: var(--text-muted);
    text-align: center;
    max-width: 860px;
    line-height: 1.48;
  }

  /* ── 6. HERO STAT ── */
  .stat-wrap { text-align: center; }
  .stat-kicker {
    font-size: 26px;
    font-style: italic;
    font-weight: 700;
    color: var(--accent);
    margin-bottom: 10px;
    letter-spacing: 0.04em;
  }
  .stat-mega {
    font-family: "Inter", "Noto Sans CJK SC", sans-serif;
    font-size: 130px;
    font-weight: 900;
    line-height: 1.05;
    letter-spacing: -0.03em;
    font-variant-numeric: tabular-nums;
    color: var(--accent);
    text-shadow: 0 14px 36px var(--accent-glow);
    margin-bottom: 16px;
  }

  /* ── 7. ICON CARD ── */
  .icard {
    width: 100%;
    max-width: 940px;
    display: flex;
    align-items: center;
    gap: 30px;
    padding: 36px 42px;
    border-radius: 20px;
    background: var(--surface-strong);
    border: 1px solid var(--border);
    box-shadow: 0 24px 56px rgba(0, 0, 0, 0.24);
  }
  .icard-ico {
    flex: 0 0 88px;
    height: 88px;
    border-radius: 50%;
    border: 1.5px solid var(--accent);
    background: var(--accent-soft);
    display: flex;
    align-items: center;
    justify-content: center;
    color: var(--accent);
    overflow: hidden;
  }
  .icard-ico svg { width: 38px; height: 38px; }
  .icard-ico img { width: 72px; height: 72px; object-fit: contain; }
  .icard-mid { flex: 1; }
  .icard-t {
    font-size: 36px;
    font-weight: 900;
    color: var(--text);
    margin-bottom: 10px;
    line-height: 1.25;
  }
  .icard-s {
    font-family: "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", sans-serif;
    font-size: 20px;
    line-height: 1.5;
    color: var(--text-muted);
  }
  .icard-kw {
    flex: 0 0 auto;
    font-size: 48px;
    font-weight: 900;
    color: var(--accent);
    letter-spacing: 0.02em;
    padding-left: 12px;
  }

  /* ── 8. COMPARE ── */
  .cmp-title {
    font-size: 34px;
    font-weight: 900;
    color: var(--text);
    margin-bottom: 26px;
    text-align: center;
  }
  .cmp-grid {
    width: 100%;
    max-width: 960px;
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 30px;
  }
  .cmp-card {
    padding: 34px 32px;
    border-radius: 18px;
    background: var(--surface-strong);
    border: 1px solid var(--border);
    box-shadow: 0 22px 48px rgba(0, 0, 0, 0.20);
    text-align: center;
  }
  .cmp-card.is-win {
    background: var(--accent-soft);
    border: 2px solid var(--accent);
  }
  .cmp-lbl {
    font-family: "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", sans-serif;
    font-size: 21px;
    font-weight: 700;
    color: var(--text-muted);
    margin-bottom: 14px;
  }
  .cmp-val {
    font-family: "Inter", "Noto Sans CJK SC", sans-serif;
    font-size: 58px;
    font-weight: 900;
    font-variant-numeric: tabular-nums;
    color: var(--text);
    margin-bottom: 10px;
  }
  .cmp-card.is-win .cmp-val { color: var(--accent); }
  .cmp-sub {
    font-family: "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", sans-serif;
    font-size: 17px;
    color: var(--text-muted);
  }

  /* ── 9. QUOTE ── */
  .quote-wrap { text-align: center; max-width: 1020px; }
  .quote-line {
    font-size: 54px;
    font-weight: 900;
    line-height: 1.38;
    color: var(--text);
    letter-spacing: 0.02em;
  }
  .quote-accent { color: var(--accent); }

  /* ── 10. OUTRO ── */
  .outro-wrap {
    text-align: center;
    display: flex;
    flex-direction: column;
    align-items: center;
  }
  .outro-brand {
    font-size: 64px;
    font-weight: 900;
    color: var(--text);
    letter-spacing: 0.03em;
    margin-bottom: 16px;
  }
  .outro-line {
    width: 220px;
    height: 3px;
    background: var(--accent);
    margin-bottom: 20px;
    border-radius: 2px;
  }
  .outro-slogan {
    font-size: 36px;
    font-weight: 800;
    color: var(--accent);
    letter-spacing: 0.04em;
    margin-bottom: 38px;
  }
  .outro-disc {
    font-family: "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", sans-serif;
    font-size: 14px;
    color: var(--text-muted);
    letter-spacing: 0.02em;
  }

  /* ── Bottom-left source badge ── */
  .src-badge {
    position: absolute;
    left: 56px;
    bottom: 84px;
    z-index: 12;
    font-family: "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", sans-serif;
    font-size: 13px;
    font-weight: 700;
    color: var(--accent);
    padding: 4px 11px;
    border-radius: 6px;
    background: var(--surface-strong);
    border: 1px solid var(--border);
  }

  /* ── Bottom cinema subtitle ── */
  .caption-bar {
    position: absolute;
    left: 56px;
    right: 56px;
    bottom: 22px;
    z-index: 15;
    text-align: center;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 6px;
  }
  .caption-text {
    display: inline-block;
    font-family: "Noto Serif CJK SC", "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", serif;
    font-size: 26px;
    font-weight: 800;
    line-height: 1.35;
    color: var(--cap-text);
    background: var(--cap-bg);
    padding: 5px 18px;
    border-radius: 8px;
    letter-spacing: 0.02em;
  }
  .caption-text:empty { display: none; }
  .caption-alt {
    display: inline-block;
    font-family: "Inter", "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", sans-serif;
    font-size: 18px;
    font-weight: 600;
    line-height: 1.35;
    color: rgba(248, 250, 252, 0.92);
    background: var(--cap-bg);
    padding: 3px 14px;
    border-radius: 6px;
    letter-spacing: 0.01em;
  }
  .caption-alt:empty { display: none; }

  /* ── Portrait 9:16 (720x1280) responsive overrides ── */
  .stage.is-vert {
    padding: 88px 34px 210px 34px;
  }
  .stage.is-vert .ps-grid,
  .stage.is-vert .ps-grid.is-right {
    inset: -88px -34px -210px -34px;
    grid-template-columns: 1fr;
    grid-template-rows: 0.95fr 1.05fr;
  }
  .stage.is-vert .ps-copy {
    padding: 34px 36px 210px 36px;
  }
  .stage.is-vert .ps-headline { font-size: 38px; }
  .stage.is-vert .sp-grid,
  .stage.is-vert .cmp-grid {
    grid-template-columns: 1fr;
    gap: 20px;
  }
  .stage.is-vert .stat-mega { font-size: 92px; }
  .stage.is-vert .ev-card { padding: 28px 26px; }
  .stage.is-vert .ev-quote { font-size: 26px; }
  .stage.is-vert .quote-line { font-size: 38px; }
  .stage.is-vert .icard { flex-direction: column; text-align: center; padding: 28px 24px; }
  .stage.is-vert .src-badge { left: 28px; bottom: 196px; }
  .stage.is-vert .caption-bar { left: 28px; right: 28px; bottom: 72px; }
  .stage.is-vert .caption-text { font-size: 24px; }
  .stage.is-vert .caption-alt { font-size: 17px; }
</style>
</head>
<body>
  <div class="stage __VERT_CLASS__">
    <div class="bg-photo-wrap" id="bgPhotoWrap">
      <img class="bg-photo-img" id="bgPhotoImg" alt="" />
      <div class="bg-photo-scrim"></div>
    </div>
    <div class="grid-overlay"></div>
    <div class="grain"></div>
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
    <div class="caption-bar">
      <span class="caption-text" id="caption"></span>
      <span class="caption-alt" id="captionAlt"></span>
    </div>
  </div>
<script>
const DATA = __PAYLOAD_JSON__;
const CHART_COLORS = DATA.chartColors || ['#C83E2B', '#1F4E79', '#2E7D5B', '#D98E26', '#6D4C7D'];
const brandNameEl = document.getElementById('brandName');
const brandSloganEl = document.getElementById('brandSlogan');
const timeCodeEl = document.getElementById('timeCode');
const chaptersEl = document.getElementById('chapters');
const canvasEl = document.getElementById('canvas');
const srcBadgeEl = document.getElementById('srcBadge');
const captionEl = document.getElementById('caption');
const captionAltEl = document.getElementById('captionAlt');
const bgPhotoWrap = document.getElementById('bgPhotoWrap');
const bgPhotoImg = document.getElementById('bgPhotoImg');
let lastIdx = -1;

const ICONS = {
  coins: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><ellipse cx="12" cy="6" rx="7" ry="3"/><path d="M5 6v6c0 1.66 3.13 3 7 3s7-1.34 7-3V6"/><path d="M5 12v6c0 1.66 3.13 3 7 3s7-1.34 7-3v-6"/></svg>',
  shield: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>',
  users: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>',
  chart: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>',
  clock: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>',
  target: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/></svg>',
};

function esc(s) {
  return String(s || '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
function fmtTime(sec) {
  const s = Math.max(0, Math.floor(sec));
  return String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0');
}
function easeOut(x) {
  const t = Math.max(0, Math.min(1, x));
  return 1 - Math.pow(1 - t, 3);
}
function fmtVal(v, display) {
  if (display) return String(display);
  const n = Number(v);
  if (!Number.isFinite(n)) return String(v || '');
  if (Math.abs(n) >= 1000) return n.toLocaleString('en-US', { maximumFractionDigits: 1 });
  return Number.isInteger(n) ? String(n) : n.toFixed(1);
}

function buildChartSvg(chart) {
  if (!chart) return '';
  const W = 980, H = 320;
  const kind = chart.kind || 'bar';
  if (kind === 'line' && Array.isArray(chart.series) && chart.series.length) {
    const padL = 62, padR = 36, padT = 38, padB = 46;
    const plotW = W - padL - padR, plotH = H - padT - padB;
    const xs = chart.x || [];
    const allV = chart.series.flatMap(s => s.values || []).filter(Number.isFinite);
    const minV = Math.min(...allV, 0);
    const maxV = Math.max(...allV, 1);
    const span = Math.max(1e-6, maxV - minV);
    const grid = [0, 0.25, 0.5, 0.75, 1].map(r => {
      const y = padT + plotH * (1 - r);
      const val = minV + span * r;
      return `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="var(--border)" stroke-dasharray="4 4"/>
              <text x="${padL - 10}" y="${(y + 4).toFixed(1)}" text-anchor="end" fill="var(--text-muted)" font-size="13" font-family="Inter,sans-serif">${esc(fmtVal(val))}</text>`;
    }).join('');
    const xTicks = xs.map((lbl, i) => {
      const x = padL + (xs.length > 1 ? (plotW * i / (xs.length - 1)) : plotW / 2);
      return `<text x="${x.toFixed(1)}" y="${H - 14}" text-anchor="middle" fill="var(--text-muted)" font-size="14" font-family="Noto Sans CJK SC,Inter,sans-serif">${esc(lbl)}</text>`;
    }).join('');
    const legend = chart.series.map((s, si) => {
      const col = CHART_COLORS[si % CHART_COLORS.length];
      const lx = padL + si * 210;
      return `<rect x="${lx}" y="6" width="16" height="4" rx="2" fill="${col}"/>
              <text x="${lx + 24}" y="13" fill="var(--text)" font-size="14" font-weight="700" font-family="Noto Sans CJK SC,sans-serif">${esc(s.name)}</text>`;
    }).join('');
    const paths = chart.series.map((s, si) => {
      const col = CHART_COLORS[si % CHART_COLORS.length];
      const vals = s.values || [];
      const pts = vals.map((v, i) => {
        const x = padL + (vals.length > 1 ? (plotW * i / (vals.length - 1)) : plotW / 2);
        const y = padT + plotH * (1 - (v - minV) / span);
        return [x, y, v];
      });
      const d = pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(' ');
      let pathLen = 0;
      for (let i = 1; i < pts.length; i++) {
        pathLen += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
      }
      pathLen = Math.max(10, Math.ceil(pathLen));
      const last = pts[pts.length - 1];
      const dots = pts.map(p => `<circle cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="5" fill="${col}" stroke="var(--surface-strong)" stroke-width="2" class="chart-dot"/>`).join('');
      return `<path d="${d}" fill="none" stroke="${col}" stroke-width="4" stroke-linecap="round" stroke-linejoin="round" class="chart-line" data-len="${pathLen}" stroke-dasharray="${pathLen}" stroke-dashoffset="${pathLen}"/>
              ${dots}
              <text x="${(last[0] + 8).toFixed(1)}" y="${(last[1] + 5).toFixed(1)}" fill="${col}" font-size="14" font-weight="800" font-family="Inter,sans-serif" class="chart-dot">${esc(fmtVal(last[2]))}</text>`;
    }).join('');
    return `<svg viewBox="0 0 ${W} ${H}">${legend}${grid}${xTicks}${paths}</svg>`;
  }

  const bars = chart.bars || [];
  if (!bars.length) return '';
  const maxV = Math.max(...bars.map(b => Math.abs(Number(b.value) || 0)), 1);

  if (kind === 'hbar') {
    const padL = 210, padR = 96, padT = 14, padB = 14;
    const rowH = Math.min(56, (H - padT - padB) / bars.length);
    const barH = Math.max(18, rowH * 0.56);
    const plotW = W - padL - padR;
    const rows = bars.map((b, i) => {
      const y = padT + i * rowH + (rowH - barH) / 2;
      const targetW = Math.max(6, (Math.abs(Number(b.value) || 0) / maxV) * plotW);
      const col = i === 0 ? CHART_COLORS[0] : CHART_COLORS[i % CHART_COLORS.length];
      return `
        <text x="${padL - 16}" y="${(y + barH / 2 + 6).toFixed(1)}" text-anchor="end" fill="var(--text)" font-size="17" font-weight="700" font-family="Noto Sans CJK SC,sans-serif">${esc(b.label)}</text>
        <rect x="${padL}" y="${y.toFixed(1)}" width="${plotW}" height="${barH.toFixed(1)}" rx="6" fill="var(--border)" opacity="0.35"/>
        <rect x="${padL}" y="${y.toFixed(1)}" width="0" height="${barH.toFixed(1)}" rx="6" fill="${col}" class="chart-hbar" data-w="${targetW.toFixed(1)}" data-i="${i}"/>
        <text x="${(padL + targetW + 12).toFixed(1)}" y="${(y + barH / 2 + 6).toFixed(1)}" fill="var(--text)" font-size="17" font-weight="800" font-family="Inter,Noto Sans CJK SC,sans-serif" class="chart-val" data-i="${i}">${esc(fmtVal(b.value, b.display))}</text>`;
    }).join('');
    return `<svg viewBox="0 0 ${W} ${H}">${rows}</svg>`;
  }

  // Default vertical bar chart
  const padL = 44, padR = 44, padT = 40, padB = 54;
  const plotW = W - padL - padR, plotH = H - padT - padB;
  const slot = plotW / bars.length;
  const bw = Math.min(110, slot * 0.54);
  const baseLine = `<line x1="${padL}" y1="${padT + plotH}" x2="${W - padR}" y2="${padT + plotH}" stroke="var(--border)" stroke-width="1.5"/>`;
  const cols = bars.map((b, i) => {
    const cx = padL + slot * i + slot / 2;
    const x = cx - bw / 2;
    const targetH = Math.max(8, (Math.abs(Number(b.value) || 0) / maxV) * plotH);
    const col = i === 0 ? CHART_COLORS[0] : CHART_COLORS[i % CHART_COLORS.length];
    return `
      <rect x="${x.toFixed(1)}" y="${(padT + plotH).toFixed(1)}" width="${bw.toFixed(1)}" height="0" rx="8" fill="${col}" class="chart-vbar" data-base="${(padT + plotH).toFixed(1)}" data-h="${targetH.toFixed(1)}" data-i="${i}"/>
      <text x="${cx.toFixed(1)}" y="${(padT + plotH - targetH - 12).toFixed(1)}" text-anchor="middle" fill="${col}" font-size="20" font-weight="900" font-family="Inter,Noto Sans CJK SC,sans-serif" class="chart-val" data-i="${i}">${esc(fmtVal(b.value, b.display))}</text>
      <text x="${cx.toFixed(1)}" y="${H - 16}" text-anchor="middle" fill="var(--text)" font-size="16" font-weight="700" font-family="Noto Sans CJK SC,sans-serif">${esc(b.label)}</text>`;
  }).join('');
  return `<svg viewBox="0 0 ${W} ${H}">${baseLine}${cols}</svg>`;
}

brandNameEl.textContent = DATA.brand || 'Loka World';
brandSloganEl.textContent = DATA.slogan ? '— ' + DATA.slogan : '';
chaptersEl.innerHTML = DATA.scenes.map((sc, i) => `
  <div class="ch-item" data-i="${i}">
    <div class="ch-label">${esc(sc.chapter || ('0' + (i + 1)))}</div>
    <div class="ch-rail"><div class="ch-fill"></div></div>
  </div>`).join('');

function renderScene(sc) {
  const badgeParts = [];
  if (sc.badge) badgeParts.push('• ' + sc.badge);
  if (sc._photo_credit && sc.type !== 'photo_split') badgeParts.push(sc._photo_credit);
  srcBadgeEl.textContent = badgeParts.join(' · ');
  srcBadgeEl.style.display = (badgeParts.length && sc.type !== 'outro') ? 'block' : 'none';

  // Atmospheric backdrop photo for non-split scenes that have a photo
  const useBgPhoto = Boolean(sc._photo_uri && sc.type !== 'photo_split' && sc.type !== 'prop_spotlight');
  bgPhotoWrap.classList.toggle('is-on', useBgPhoto);
  if (useBgPhoto) bgPhotoImg.src = sc._photo_uri;

  if (sc.type === 'photo_split') {
    const photoHtml = sc._photo_uri
      ? `<div class="ps-photo-frame anim" data-d="0.04">
           <img class="ps-photo-img kb-img" src="${sc._photo_uri}" alt="" />
           ${sc._photo_credit ? `<div class="ps-credit">${esc(sc._photo_credit)}</div>` : ''}
         </div>`
      : `<div class="ps-photo-frame anim" data-d="0.04">
           <div class="ps-photo-fallback">
             <div class="ps-fb-tag">${esc(DATA.brand || 'LOKA WORLD')} · ${esc(sc.badge || 'BRIEF')}</div>
             <div class="ps-fb-num">01</div>
             <div class="ps-fb-bars">
               <span style="height:42%;opacity:0.35"></span>
               <span style="height:68%;opacity:0.55"></span>
               <span style="height:92%;opacity:0.88"></span>
               <span style="height:58%;opacity:0.45"></span>
               <span style="height:78%;opacity:0.65"></span>
             </div>
           </div>
         </div>`;
    const copyHtml = `
      <div class="ps-copy">
        <div class="ps-kicker anim" data-d="0.08">${esc(sc.kicker || sc.chapter)}</div>
        <div class="ps-rule anim" data-d="0.14"></div>
        <div class="ps-headline anim" data-d="0.18">${esc(sc.headline)}</div>
        ${sc.sub ? `<div class="ps-sub anim" data-d="0.28">${esc(sc.sub)}</div>` : ''}
        ${sc._prop_uri ? `<img class="ps-prop-badge float-prop anim" data-d="0.34" src="${sc._prop_uri}" alt="" />` : ''}
      </div>`;
    const isRight = sc.align === 'right';
    canvasEl.innerHTML = `<div class="ps-grid ${isRight ? 'is-right' : ''}">${isRight ? copyHtml + photoHtml : photoHtml + copyHtml}</div>`;
  } else if (sc.type === 'chart') {
    const unit = (sc.chart && sc.chart.unit) || '';
    canvasEl.innerHTML = `
      <div class="ch-card anim" data-d="0.04">
        <div class="ch-head">
          <div class="ch-title">${esc(sc.title || (sc.chart && sc.chart.title) || sc.chapter)}</div>
          ${unit ? `<div class="ch-unit">${esc(unit)}</div>` : ''}
        </div>
        ${sc.sub ? `<div class="ch-sub">${esc(sc.sub)}</div>` : ''}
        <div class="ch-svg-box">${buildChartSvg(sc.chart)}</div>
      </div>`;
  } else if (sc.type === 'evidence') {
    let qHtml = esc(sc.quote || '');
    const hl = esc(sc.highlight || '');
    if (hl && qHtml.includes(hl)) {
      qHtml = qHtml.replace(hl, `<span class="ev-hl">${hl}</span>`);
    }
    const initials = (sc.speaker || 'L').slice(0, 1);
    canvasEl.innerHTML = `
      <div class="ev-card anim" data-d="0.06">
        <div class="ev-meta">
          <div class="ev-who">
            <div class="ev-avatar">${esc(initials)}</div>
            <div>
              <div class="ev-speaker">${esc(sc.speaker)}</div>
              ${sc.role ? `<div class="ev-role">${esc(sc.role)}</div>` : ''}
            </div>
          </div>
          ${sc.source ? `<div class="ev-source">${esc(sc.source)}</div>` : ''}
        </div>
        <div class="ev-quote">“${qHtml}”</div>
      </div>`;
  } else if (sc.type === 'prop_spotlight') {
    const bulletsHtml = (sc.bullets || []).map((b, i) => `
      <li class="anim" data-d="${(0.24 + i * 0.12).toFixed(2)}"><span class="sp-dot"></span><span>${esc(b)}</span></li>`).join('');
    let visualHtml = `<div class="sp-halo"></div>`;
    if (sc._prop_uri) {
      visualHtml += `<img class="sp-prop-img float-prop anim" data-d="0.10" src="${sc._prop_uri}" alt="" />`;
    } else if (sc._photo_uri) {
      visualHtml += `<div class="sp-photo-fallback anim" data-d="0.10"><img class="kb-img" src="${sc._photo_uri}" alt="" /></div>`;
    } else {
      visualHtml += `<div class="icard-ico anim" data-d="0.10" style="width:150px;height:150px;z-index:2">${ICONS.target}</div>`;
    }
    canvasEl.innerHTML = `
      <div class="sp-grid">
        <div class="sp-copy">
          <div class="ps-kicker anim" data-d="0.06">${esc(sc.kicker || sc.chapter)}</div>
          <div class="ps-rule anim" data-d="0.12"></div>
          <div class="ps-headline anim" data-d="0.16">${esc(sc.headline)}</div>
          ${bulletsHtml ? `<ul class="sp-bullets">${bulletsHtml}</ul>` : ''}
        </div>
        <div class="sp-stage">${visualHtml}</div>
      </div>`;
  } else if (sc.type === 'arrow') {
    canvasEl.innerHTML = `
      <div class="arrow-row">
        <div class="glass-box anim" data-d="0.04">${esc(sc.left)}</div>
        <svg class="arrow-svg anim" data-d="0.18" viewBox="0 0 150 44" fill="none">
          <line x1="6" y1="22" x2="132" y2="22" stroke="var(--accent)" stroke-width="5" stroke-linecap="round"/>
          <polyline points="116,8 136,22 116,36" stroke="var(--accent)" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>
        </svg>
        <div class="glass-box accent anim" data-d="0.28">${esc(sc.right)}</div>
      </div>
      ${sc.sub ? `<div class="scene-sub anim" data-d="0.38">${esc(sc.sub)}</div>` : ''}`;
  } else if (sc.type === 'hero_stat') {
    canvasEl.innerHTML = `
      <div class="stat-wrap">
        <div class="stat-kicker anim" data-d="0.04">${esc(sc.kicker)}</div>
        <div class="stat-mega anim" data-d="0.12">${esc(sc.stat)}</div>
        ${sc.sub ? `<div class="scene-sub anim" data-d="0.26">${esc(sc.sub)}</div>` : ''}
      </div>`;
  } else if (sc.type === 'icon_card') {
    const ico = sc._prop_uri ? `<img src="${sc._prop_uri}" alt="" />` : (ICONS[sc.icon] || ICONS.chart);
    canvasEl.innerHTML = `
      <div class="icard anim" data-d="0.06">
        <div class="icard-ico">${ico}</div>
        <div class="icard-mid">
          <div class="icard-t">${esc(sc.title)}</div>
          ${sc.sub ? `<div class="icard-s">${esc(sc.sub)}</div>` : ''}
        </div>
        ${sc.keyword ? `<div class="icard-kw anim" data-d="0.24">${esc(sc.keyword)}</div>` : ''}
      </div>`;
  } else if (sc.type === 'compare') {
    const L = sc.left || {}, R = sc.right || {};
    canvasEl.innerHTML = `
      ${sc.title ? `<div class="cmp-title anim" data-d="0.04">${esc(sc.title)}</div>` : ''}
      <div class="cmp-grid">
        <div class="cmp-card ${L.win ? 'is-win' : ''} anim" data-d="0.12">
          <div class="cmp-lbl">${esc(L.label)}</div>
          <div class="cmp-val">${esc(L.value)}</div>
          <div class="cmp-sub">${esc(L.sub)}</div>
        </div>
        <div class="cmp-card ${R.win ? 'is-win' : ''} anim" data-d="0.22">
          <div class="cmp-lbl">${esc(R.label)}</div>
          <div class="cmp-val">${esc(R.value)}</div>
          <div class="cmp-sub">${esc(R.sub)}</div>
        </div>
      </div>`;
  } else if (sc.type === 'quote') {
    let l2 = esc(sc.line2 || '');
    const hl = esc(sc.highlight || '');
    if (hl && l2.includes(hl)) {
      l2 = l2.replace(hl, `<span class="quote-accent">${hl}</span>`);
    }
    canvasEl.innerHTML = `
      <div class="quote-wrap">
        <div class="quote-line anim" data-d="0.06">${esc(sc.line1)}</div>
        ${l2 ? `<div class="quote-line anim" data-d="0.20">${l2}</div>` : ''}
      </div>`;
  } else if (sc.type === 'outro') {
    canvasEl.innerHTML = `
      <div class="outro-wrap">
        <div class="outro-brand anim" data-d="0.06">${esc(sc.brand || DATA.brand)}</div>
        <div class="outro-line anim" data-d="0.16"></div>
        <div class="outro-slogan anim" data-d="0.22">${esc(sc.slogan || DATA.slogan)}</div>
        ${sc.disclaimer ? `<div class="outro-disc anim" data-d="0.34">${esc(sc.disclaimer)}</div>` : ''}
      </div>`;
  }
}

window.__seek = function(tSec) {
  const total = Math.max(0.1, DATA.totalDuration || 1);
  const clamped = Math.max(0, Math.min(total - 0.001, tSec));
  timeCodeEl.textContent = fmtTime(clamped) + ' / ' + fmtTime(total);

  let idx = DATA.scenes.length - 1;
  for (let i = 0; i < DATA.scenes.length; i++) {
    if (clamped < DATA.scenes[i].end_s) { idx = i; break; }
  }
  const sc = DATA.scenes[idx];
  const localT = Math.max(0, clamped - sc.start_s);
  const dur = Math.max(0.1, sc.duration_s);
  const localFrac = Math.max(0, Math.min(1, localT / dur));

  chaptersEl.querySelectorAll('.ch-item').forEach((el, i) => {
    el.classList.toggle('is-done', i < idx);
    el.classList.toggle('is-active', i === idx);
    const fill = el.querySelector('.ch-fill');
    if (fill) fill.style.width = (i < idx ? 100 : (i === idx ? localFrac * 100 : 0)).toFixed(1) + '%';
  });

  if (idx !== lastIdx) {
    lastIdx = idx;
    renderScene(sc);
  }

  // Spring overshoot + directional camera drift so scenes never feel static
  function springOut(x) {
    const t = Math.max(0, Math.min(1, x));
    const c1 = 1.45, c3 = c1 + 1;
    return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2);
  }
  const fadeOut = Math.max(0, Math.min(1, (dur - localT) / 0.28));
  const exitShift = (1 - fadeOut) * -28;
  // Subtle continuous camera push across non-split scenes
  if (sc.type !== 'photo_split') {
    const camScale = (1.00 + 0.032 * localFrac).toFixed(4);
    canvasEl.style.transform = `scale(${camScale}) translateY(${exitShift.toFixed(1)}px)`;
  } else {
    canvasEl.style.transform = `translateY(${exitShift.toFixed(1)}px)`;
  }
  timeCodeEl.textContent = (sc.chapter ? sc.chapter + ' · ' : '') + fmtTime(clamped);

  canvasEl.querySelectorAll('.anim').forEach(el => {
    const d = parseFloat(el.dataset.d || '0');
    const rawP = (localT - d) / 0.48;
    const op = easeOut(rawP);
    const sp = springOut(rawP);
    el.style.opacity = (op * fadeOut).toFixed(3);
    if (el.classList.contains('float-prop')) {
      const bob = Math.sin(localT * 2.6) * 8;
      el.style.transform = `translateY(${(((1 - sp) * 24) + bob).toFixed(1)}px) scale(${(0.88 + 0.12 * sp).toFixed(3)})`;
    } else if (el.classList.contains('ev-card')) {
      el.style.transform = `rotate(-0.55deg) translateY(${((1 - sp) * 24).toFixed(1)}px)`;
    } else {
      el.style.transform = `translateY(${((1 - sp) * 22).toFixed(1)}px)`;
    }
  });

  // Ken Burns slow drift on real photos
  const kbScale = (1.02 + 0.09 * localFrac).toFixed(4);
  const kbX = ((localFrac - 0.5) * -14).toFixed(1);
  if (bgPhotoWrap.classList.contains('is-on')) {
    bgPhotoImg.style.transform = `scale(${kbScale}) translateX(${kbX}px)`;
  }
  canvasEl.querySelectorAll('.kb-img').forEach(img => {
    img.style.transform = `scale(${kbScale}) translateX(${kbX}px)`;
  });

  // Evidence highlighter sweep animation (starts at 0.55s, sweeps over 0.9s)
  canvasEl.querySelectorAll('.ev-hl').forEach(hl => {
    const hp = easeOut((localT - 0.55) / 0.90);
    hl.style.backgroundSize = `${(hp * 100).toFixed(1)}% 100%`;
  });

  // Animated SVG charts
  canvasEl.querySelectorAll('.chart-vbar').forEach(bar => {
    const i = parseInt(bar.dataset.i || '0', 10);
    const p = easeOut((localT - (0.28 + i * 0.12)) / 0.65);
    const base = parseFloat(bar.dataset.base || '0');
    const h = parseFloat(bar.dataset.h || '0') * p;
    bar.setAttribute('height', h.toFixed(1));
    bar.setAttribute('y', (base - h).toFixed(1));
  });
  canvasEl.querySelectorAll('.chart-hbar').forEach(bar => {
    const i = parseInt(bar.dataset.i || '0', 10);
    const p = easeOut((localT - (0.24 + i * 0.10)) / 0.65);
    const w = parseFloat(bar.dataset.w || '0') * p;
    bar.setAttribute('width', w.toFixed(1));
  });
  canvasEl.querySelectorAll('.chart-val').forEach(txt => {
    const i = parseInt(txt.dataset.i || '0', 10);
    const p = easeOut((localT - (0.55 + i * 0.10)) / 0.35);
    txt.setAttribute('opacity', (p * fadeOut).toFixed(3));
  });
  canvasEl.querySelectorAll('.chart-line').forEach(path => {
    const len = parseFloat(path.dataset.len || '100');
    const p = easeOut((localT - 0.25) / 1.35);
    path.setAttribute('stroke-dashoffset', (len * (1 - p)).toFixed(1));
  });
  canvasEl.querySelectorAll('.chart-dot').forEach(dot => {
    const p = easeOut((localT - 0.95) / 0.45);
    dot.setAttribute('opacity', (p * fadeOut).toFixed(3));
  });

  const caps = sc.captions || [];
  let capText = '';
  for (let i = 0; i < caps.length; i++) {
    if (localT >= caps[i].start && localT <= caps[i].end + 0.18) {
      capText = caps[i].text;
      break;
    }
  }
  if (!capText && caps.length && localT <= (sc.audio_s || sc.duration_s)) {
    capText = caps[caps.length - 1].text;
  }
  captionEl.textContent = capText;

  if (captionAltEl) {
    const altCaps = sc.captions_alt || [];
    let altText = '';
    for (let i = 0; i < altCaps.length; i++) {
      if (localT >= altCaps[i].start && localT <= altCaps[i].end + 0.18) {
        altText = altCaps[i].text;
        break;
      }
    }
    if (!altText && altCaps.length && localT <= (sc.audio_s || sc.duration_s)) {
      altText = altCaps[altCaps.length - 1].text;
    }
    if (!altText && DATA.subLang === 'bi' && sc.subtitle_alt && localT <= (sc.audio_s || sc.duration_s)) {
      altText = sc.subtitle_alt;
    }
    captionAltEl.textContent = altText;
  }
};
window.__seek(0);
</script>
</body>
</html>"""


def build_player_html(storyboard: Dict[str, Any], total_duration_s: float) -> str:
    """Editorial magazine player supporting 16:9 (1280x720) & 9:16 (720x1280) with theme palette & bilingual subtitles."""
    pal = get_palette(storyboard.get("theme"))
    vid_w, vid_h = get_video_dimensions(storyboard.get("aspect"))
    is_vert = vid_h > vid_w
    is_light = pal.get("mode") == "light"
    css_vars = "\n".join([
        f"    --bg: {pal['bg']};",
        f"    --bg-grad: {pal['bg_grad']};",
        f"    --surface: {pal['surface']};",
        f"    --surface-strong: {pal['surface_strong']};",
        f"    --border: {pal['border']};",
        f"    --text: {pal['text']};",
        f"    --text-muted: {pal['text_muted']};",
        f"    --accent: {pal['accent']};",
        f"    --accent-soft: {pal['accent_soft']};",
        f"    --accent-glow: {pal['accent_glow']};",
        f"    --hl-bg: {pal['highlight_bg']};",
        f"    --hl-text: {pal['highlight_text']};",
        f"    --cap-bg: {pal['caption_bg']};",
        f"    --cap-text: {pal['caption_text']};",
        f"    --scrim: {pal['scrim']};",
        f"    --grid-line: {'rgba(24,23,21,0.035)' if is_light else 'rgba(255,255,255,0.03)'};",
        f"    --grain-opacity: {'0.16' if is_light else '0.11'};",
        f"    --vignette-edge: {'rgba(24,20,14,0.12)' if is_light else 'rgba(0,0,0,0.62)'};",
    ])
    payload_json = json.dumps({
        "title": storyboard["title"],
        "brand": storyboard.get("brand") or "Loka World",
        "slogan": storyboard.get("slogan") or "",
        "lang": storyboard.get("lang") or "zh",
        "subLang": _sanitize_sub_lang(storyboard.get("sub_lang") or "bi"),
        "aspect": _sanitize_aspect(storyboard.get("aspect")),
        "theme": pal["id"],
        "chartColors": pal["chart_colors"],
        "totalDuration": total_duration_s,
        "scenes": storyboard["scenes"],
    }, ensure_ascii=False).replace("</", "<\\/")

    return (
        _PLAYER_HTML_TEMPLATE
        .replace("__LANG__", html.escape(storyboard.get("lang") or "zh"))
        .replace("__W__", str(vid_w))
        .replace("__H__", str(vid_h))
        .replace("__VERT_CLASS__", "is-vert" if is_vert else "")
        .replace("__CSS_VARS__", css_vars)
        .replace("__PAYLOAD_JSON__", payload_json)
    )


# ────────────────────────────────────────────────── Playwright + FFmpeg ──

def render_video_mp4(html_path: Path, audio_wav: Path, total_duration_s: float,
                     out_mp4: Path, progress_cb: Optional[ProgressFn] = None,
                     *, width: int = VIDEO_WIDTH, height: int = VIDEO_HEIGHT) -> None:
    from playwright.sync_api import sync_playwright

    total_frames = max(1, int(math.ceil(total_duration_s * VIDEO_FPS)))
    tmp_mp4 = out_mp4.with_suffix(".tmp.mp4")

    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "image2pipe", "-vcodec", "mjpeg", "-framerate", str(VIDEO_FPS), "-i", "-",
        "-i", str(audio_wav),
        "-vf", f"scale={width}:{height}",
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
            page = browser.new_page(viewport={"width": width, "height": height})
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
                          aspect: Optional[str] = None,
                          sub_lang: Optional[str] = None,
                          voice: Optional[str] = None,
                          bonus_quotes: Optional[List[Dict[str, Any]]] = None,
                          complete_fn: Optional[CompleteFn] = None,
                          progress_cb: Optional[ProgressFn] = None) -> Dict[str, Any]:
    out_mp4 = project_dir / VIDEO_FILENAME
    meta_path = project_dir / META_FILENAME
    req_aspect = _sanitize_aspect(aspect) if aspect is not None else None
    req_sub_lang = _sanitize_sub_lang(sub_lang) if sub_lang is not None else None
    req_voice = normalize_voice_profile(voice) if voice is not None else None
    clean_bonus = _sanitize_bonus_quotes(bonus_quotes) if bonus_quotes else None

    if _current_artifact(project_dir, out_mp4) and not force and storyboard is None and not clean_bonus and meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("status") == "done" and meta.get("engine") == EDITORIAL_42_ENGINE:
                meta_aspect = _sanitize_aspect(meta.get("aspect"))
                meta_sub = _sanitize_sub_lang(meta.get("sub_lang") or meta.get("lang") or "zh")
                meta_voice = normalize_voice_profile(meta.get("voice_profile"))
                aspect_ok = req_aspect is None or meta_aspect == req_aspect
                sub_ok = req_sub_lang is None or meta_sub == req_sub_lang
                voice_ok = req_voice is None or meta_voice == req_voice
                if aspect_ok and sub_ok and voice_ok:
                    return meta
        except Exception:
            pass

    ok, err = check_dependencies()
    if not ok:
        raise RuntimeError(err)

    t0 = time.time()
    user_edited_sb: Optional[Dict[str, Any]] = None
    if storyboard is not None:
        sb_in = dict(storyboard)
        if req_aspect is not None:
            sb_in["aspect"] = req_aspect
        if req_sub_lang is not None:
            sb_in["sub_lang"] = req_sub_lang
        if clean_bonus:
            sb_in["bonus_quotes"] = clean_bonus
        sb = save_script(project_dir, sb_in)
        if clean_bonus:
            sb = _weave_bonus_quotes(sb, clean_bonus, sb.get("lang") or "zh", _sanitize_sub_lang(sb.get("sub_lang")))
            sb = save_script(project_dir, sb)
        user_edited_sb = sb
    else:
        if progress_cb:
            progress_cb(5, "Preparing 4.2 editorial script...")
        saved_existing = load_saved_script(project_dir)
        eff_aspect = req_aspect or (saved_existing.get("aspect") if saved_existing else "9:16") or "9:16"
        eff_sub_lang = req_sub_lang or (saved_existing.get("sub_lang") if saved_existing else "bi") or "bi"
        sb = ensure_script(
            project_dir,
            force=False,
            complete_fn=complete_fn,
            aspect=eff_aspect,
            sub_lang=eff_sub_lang,
            bonus_quotes=clean_bonus,
        )
        # If user previously saved custom edits to 05e_report_script.json, honor them
        if saved_existing is not None:
            user_edited_sb = sb

    eff_aspect = _sanitize_aspect(req_aspect or sb.get("aspect"))
    eff_sub_lang = _sanitize_sub_lang(req_sub_lang or sb.get("sub_lang") or "bi")
    eff_voice = normalize_voice_profile(req_voice or sb.get("voice"))
    eff_bonus = clean_bonus or _sanitize_bonus_quotes(sb.get("bonus_quotes"))
    vid_w, vid_h = get_42_dimensions(eff_aspect)

    render_info = render_42_video(
        project_dir,
        out_mp4,
        aspect=eff_aspect,
        sub_lang=eff_sub_lang,
        voice_profile=eff_voice,
        bonus_quotes=eff_bonus,
        storyboard=user_edited_sb,
        progress_cb=progress_cb,
    )

    meta = {
        "status": "done",
        "progress": 100,
        "stage": "Ready",
        "title": render_info.get("title") or sb["title"],
        "lang": render_info.get("lang") or sb.get("lang") or "zh",
        "sub_lang": eff_sub_lang,
        "theme": "obsidian_gold",
        "aspect": eff_aspect,
        "width": vid_w,
        "height": vid_h,
        "fps": render_info.get("fps", 20),
        "engine": EDITORIAL_42_ENGINE,
        "voice": render_info.get("voice"),
        "voice_profile": render_info.get("voice_profile", eff_voice),
        "rate": render_info.get("rate"),
        "bgm": True,
        "duration_s": render_info.get("duration_s", 0.0),
        "segments": render_info.get("segments", 0),
        "scenes": render_info.get("scenes", len(sb["scenes"])),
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
    has_script = _current_artifact(project_dir, project_dir / SCRIPT_FILENAME)
    if _current_artifact(project_dir, out_mp4) and meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("status") == "done":
                return {**meta, "has_script": has_script}
        except Exception:
            pass
    if job and job.get("status") != "done":
        return {**job, "has_script": has_script}
    ok, err = check_dependencies()
    return {"status": "idle", "progress": 0, "stage": "", "has_script": has_script,
            "available": ok, **({"error": err} if not ok else {})}


def start_video_job(
    project_id: str,
    project_dir: Path,
    *,
    force: bool = False,
    storyboard: Optional[Dict[str, Any]] = None,
    aspect: Optional[str] = None,
    sub_lang: Optional[str] = None,
    voice: Optional[str] = None,
    bonus_quotes: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    ok, err = check_dependencies()
    if not ok:
        return {"status": "error", "progress": 0, "stage": "Unavailable", "error": err}

    req_aspect = _sanitize_aspect(aspect) if aspect is not None else None
    req_sub_lang = _sanitize_sub_lang(sub_lang) if sub_lang is not None else None
    req_voice = normalize_voice_profile(voice) if voice is not None else None
    clean_bonus = _sanitize_bonus_quotes(bonus_quotes) if bonus_quotes else None

    if storyboard is not None:
        sb_in = dict(storyboard)
        if req_aspect is not None:
            sb_in["aspect"] = req_aspect
        if req_sub_lang is not None:
            sb_in["sub_lang"] = req_sub_lang
        if req_voice is not None:
            sb_in["voice"] = req_voice
        if clean_bonus:
            sb_in["bonus_quotes"] = clean_bonus
        # Validate & persist user's edited script immediately before queueing
        storyboard = save_script(project_dir, sb_in)
        if clean_bonus:
            storyboard = _weave_bonus_quotes(
                storyboard, clean_bonus, storyboard.get("lang") or "zh", _sanitize_sub_lang(storyboard.get("sub_lang"))
            )
            storyboard = save_script(project_dir, storyboard)
        force = True

    if not force:
        cur = get_video_status(project_id, project_dir)
        if cur.get("status") in ("queued", "running"):
            return cur
        if cur.get("status") == "done":
            cur_aspect = _sanitize_aspect(cur.get("aspect"))
            cur_sub = _sanitize_sub_lang(cur.get("sub_lang") or cur.get("lang") or "zh")
            cur_voice = normalize_voice_profile(cur.get("voice_profile"))
            aspect_mismatch = req_aspect is not None and cur_aspect != req_aspect
            sub_mismatch = req_sub_lang is not None and cur_sub != req_sub_lang
            voice_mismatch = req_voice is not None and cur_voice != req_voice
            if aspect_mismatch or sub_mismatch or voice_mismatch or clean_bonus:
                force = True
            else:
                return cur

    with _JOBS_LOCK:
        cur = _JOBS.get(project_id)
        if cur and cur.get("status") in ("queued", "running"):
            return dict(cur)
        state = {
            "status": "queued",
            "progress": 3,
            "stage": "Queued for rendering...",
            **({"aspect": req_aspect} if req_aspect else {}),
            **({"sub_lang": req_sub_lang} if req_sub_lang else {}),
            **({"voice_profile": req_voice} if req_voice else {}),
        }
        _JOBS[project_id] = state

    def _update(pct: int, stage: str, status: str = "running", extra: Optional[Dict[str, Any]] = None):
        with _JOBS_LOCK:
            d = {"status": status, "progress": pct, "stage": stage}
            if req_aspect:
                d["aspect"] = req_aspect
            if req_sub_lang:
                d["sub_lang"] = req_sub_lang
            if req_voice:
                d["voice_profile"] = req_voice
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
                    aspect=req_aspect,
                    sub_lang=req_sub_lang,
                    voice=req_voice,
                    bonus_quotes=clean_bonus,
                    progress_cb=lambda pct, st: _update(pct, st),
                )
                _update(100, "Ready", status="done", extra=meta)
            except Exception as e:
                logger.exception(f"report_video failed for {project_id}: {e}")
                _update(0, "Failed", status="error", extra={"error": str(e)[:300]})

    threading.Thread(target=_worker, name=f"report-video-{project_id}", daemon=True).start()
    return dict(state)
