"""
report_video.py — Voiceover-driven 3D studio-lit explainer video generator for Loka reports.

Visual system inspired by HeyChengC/wallstreet-explainer (MIT):
  - Volumetric dark-slate studio lighting + subtle noise grain
  - 3D perspective tilted cards, glossy bevels, deep cast shadows
  - 6 rich visual scene templates:
      1. cover     — 3D tilted display title + giant translucent watermark
      2. vs        — 3D tilted dual-card showdown with metallic VS badge
      3. columns   — 3D beveled rising columns with floating top values
      4. chain     — 3D stacked domino/logic cards with numbered badges & stats
      5. gauge     — 3D glowing donut ring for key probability / share
      6. checklist — 3D glass status pills for takeaways & next checks

Voiceover-driven timing:
  - DeepSeek turns 05c_report.md into 5-6 structured JSON scenes (auto zh/en).
  - edge-tts synthesizes per-scene MP3s (zh-CN-XiaoxiaoNeural / en-US-ChristopherNeural)
    and ffprobe measures exact durations so voiceover drives scene pacing & captions.
  - Playwright Chromium renders 1280x720 @ 24fps via deterministic window.__seek(t)
    piped straight into FFmpeg → 05e_report.mp4.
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

VIDEO_FILENAME = "05e_report.mp4"
META_FILENAME = "05e_report_video.json"

VIDEO_WIDTH = 1280
VIDEO_HEIGHT = 720
VIDEO_FPS = 24
SCENE_PAD_S = 0.55

DEFAULT_VOICES = {
    "zh": ["zh-CN-XiaoxiaoNeural", "zh-CN-YunyangNeural"],
    "en": ["en-US-ChristopherNeural", "en-US-AndrewNeural"],
}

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
    """Return (core_markdown_without_appendix, exhibits, title)."""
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
    return core[:6500], exhibits, title


# ───────────────────────────────────────────────────────────── storyboard ──

def _storyboard_sys(lang: str) -> str:
    if lang == "zh":
        return (
            "你是一位华尔街财经短视频编导（小Lin说 / 3D信息图风格）。把模拟报告改编成 "
            "45-65 秒、节奏紧凑、数据精准的 5-6 幕解说分镜脚本。\n\n"
            "严格规则：\n"
            "1. 只能使用报告中真实存在的数字和结论，严禁编造任何数字，也严禁照抄下方示例里的数字（如 75、105.8 等）。\n"
            "2. 每幕口播（narration）26-50 字，口语化、有钩子、像财经短片解说。\n"
            "3. 尽量丰富场景类型，优先用 vs（双方案对决）、columns（3D柱状图）、chain（逻辑链/风险链）、checklist（核查药丸卡）；只有当报告中明确给出了百分比/概率时才使用 gauge（圆环仪表），否则不要用 gauge。\n"
            "4. 只返回严格合法的 JSON，不要任何多余文字。\n\n"
            "JSON 格式：\n"
            "{\n"
            '  "title": "短标题（<=18字）",\n'
            '  "scenes": [\n'
            '    {"type": "cover", "kicker": "LOKA WORLD · 决策推演", "title": "吸睛主标题（<=16字）", "subtitle": "一句话悬念", "watermark": "?", "narration": "开场口播"},\n'
            '    {"type": "vs", "kicker": "核心对决", "title": "拿着哪个更划算？", "left": {"label": "方案A", "value": "105.8万", "sub": "期末净资产"}, "right": {"label": "方案B", "value": "172.3万", "sub": "期末净资产", "win": true}, "narration": "口播"},\n'
            '    {"type": "columns", "kicker": "关键数据", "title": "核心数字拆解", "items": [{"label": "项1", "value": 43.2, "display": "43.2万", "tone": "amber"}, {"label": "项2", "value": 105.8, "display": "105.8万", "tone": "purple"}, {"label": "项3", "value": 172.3, "display": "172.3万", "tone": "teal"}], "narration": "口播"},\n'
            '    {"type": "chain", "kicker": "一环扣一环", "title": "不能忽视的风险与摩擦", "items": [{"title": "标题", "sub": "简短说明", "stat": "43.2万", "highlight": false}], "narration": "口播"},\n'
            '    {"type": "gauge", "kicker": "关键概率", "title": "模拟胜率/概率", "percent": 75, "label": "核心指标说明", "caption": "一句话解读", "narration": "口播"},\n'
            '    {"type": "checklist", "kicker": "行动清单", "title": "做决定前，先核实这3件事", "items": [{"title": "核实项1", "sub": "具体怎么查", "status": "ok|warn"}], "narration": "结尾口播"}\n'
            "  ]\n"
            "}\n"
            "注意：columns 2-4项，chain 2-3项，checklist 2-3项；必须包含 cover 开头和 checklist 结尾。"
        )
    return (
        "You are a Wall Street 3D motion-graphics explainer producer. Turn the report into a tight "
        "45-65 second narrated storyboard (5-6 scenes).\n\n"
        "STRICT RULES:\n"
        "1. Use ONLY numbers and facts from the report. Never invent figures or copy example numbers from this schema.\n"
        "2. Keep each narration punchy (20-36 English words, spoken documentary style).\n"
        "3. Vary scene types: cover, vs (head-to-head), columns (3D vertical bars), chain (stacked logic/risk steps), checklist (final takeaways). Only use gauge when the report explicitly states a percentage/probability.\n"
        "4. Return ONLY valid JSON:\n"
        "{\n"
        '  "title": "Short title",\n'
        '  "scenes": [\n'
        '    {"type": "cover", "kicker": "LOKA WORLD · BRIEF", "title": "Punchy Title", "subtitle": "Hook line", "watermark": "?", "narration": "..."},\n'
        '    {"type": "vs", "kicker": "HEAD TO HEAD", "title": "Which path wins?", "left": {"label": "Option A", "value": "$1.06M", "sub": "Net worth"}, "right": {"label": "Option B", "value": "$1.72M", "sub": "Net worth", "win": true}, "narration": "..."},\n'
        '    {"type": "columns", "kicker": "THE NUMBERS", "title": "Key comparison", "items": [{"label": "A", "value": 100, "display": "$100k", "tone": "purple"}, {"label": "B", "value": 180, "display": "$180k", "tone": "teal"}], "narration": "..."},\n'
        '    {"type": "chain", "kicker": "KEY RISKS", "title": "What could shift the call", "items": [{"title": "Risk 1", "sub": "Short note", "stat": "23%", "highlight": true}], "narration": "..."},\n'
        '    {"type": "checklist", "kicker": "BEFORE DECIDING", "title": "3 things to verify first", "items": [{"title": "Check 1", "sub": "How to verify", "status": "ok"}], "narration": "..."}\n'
        "  ]\n"
        "}\n"
    )


def _sanitize_storyboard(obj: Any, fallback_title: str, lang: str) -> Optional[Dict[str, Any]]:
    if not isinstance(obj, dict) or not isinstance(obj.get("scenes"), list):
        return None
    valid_types = {"cover", "vs", "columns", "chain", "gauge", "checklist"}
    scenes: List[Dict[str, Any]] = []
    for raw in obj["scenes"][:7]:
        if not isinstance(raw, dict):
            continue
        stype = str(raw.get("type") or "").strip().lower()
        narration = re.sub(r"\s+", " ", str(raw.get("narration") or "")).strip()
        if stype not in valid_types or not narration:
            continue
        sc: Dict[str, Any] = {
            "type": stype,
            "kicker": str(raw.get("kicker") or "").strip()[:48],
            "title": str(raw.get("title") or fallback_title).strip()[:64],
            "narration": narration[:320],
        }
        if stype == "cover":
            sc["subtitle"] = str(raw.get("subtitle") or "").strip()[:110]
            wm = str(raw.get("watermark") or "?").strip()[:4]
            sc["watermark"] = wm or "?"
        elif stype == "vs":
            left, right = raw.get("left"), raw.get("right")
            if not isinstance(left, dict) or not isinstance(right, dict):
                continue
            sc["left"] = {
                "label": str(left.get("label") or "A").strip()[:28],
                "value": str(left.get("value") or "—").strip()[:24],
                "sub": str(left.get("sub") or "").strip()[:40],
                "win": bool(left.get("win")),
            }
            sc["right"] = {
                "label": str(right.get("label") or "B").strip()[:28],
                "value": str(right.get("value") or "—").strip()[:24],
                "sub": str(right.get("sub") or "").strip()[:40],
                "win": bool(right.get("win")),
            }
        elif stype == "columns":
            items = []
            tones = ("purple", "teal", "amber", "blue")
            for i, it in enumerate((raw.get("items") or [])[:4]):
                if isinstance(it, dict) and it.get("label"):
                    try:
                        val = float(it.get("value"))
                        if not math.isfinite(val):
                            val = 0.0
                    except (TypeError, ValueError):
                        val = 0.0
                    tone = it.get("tone") if it.get("tone") in tones else tones[i % len(tones)]
                    items.append({
                        "label": str(it.get("label") or "").strip()[:24],
                        "value": val,
                        "display": str(it.get("display") or f"{val:g}").strip()[:22],
                        "tone": tone,
                    })
            if len(items) < 2:
                continue
            sc["items"] = items
        elif stype == "chain":
            items = []
            for it in (raw.get("items") or [])[:3]:
                if isinstance(it, dict) and (it.get("title") or it.get("text")):
                    items.append({
                        "title": str(it.get("title") or it.get("text") or "").strip()[:44],
                        "sub": str(it.get("sub") or "").strip()[:60],
                        "stat": str(it.get("stat") or "").strip()[:22],
                        "highlight": bool(it.get("highlight")),
                    })
            if not items:
                continue
            sc["items"] = items
        elif stype == "gauge":
            try:
                pct = float(raw.get("percent", 50))
                if not math.isfinite(pct):
                    pct = 50.0
            except (TypeError, ValueError):
                pct = 50.0
            sc["percent"] = max(0.0, min(100.0, pct))
            sc["label"] = str(raw.get("label") or "").strip()[:40]
            sc["caption"] = str(raw.get("caption") or "").strip()[:80]
        elif stype == "checklist":
            items = []
            for it in (raw.get("items") or [])[:3]:
                if isinstance(it, dict) and (it.get("title") or it.get("text")):
                    items.append({
                        "title": str(it.get("title") or it.get("text") or "").strip()[:44],
                        "sub": str(it.get("sub") or "").strip()[:68],
                        "status": "warn" if it.get("status") == "warn" else "ok",
                    })
                elif isinstance(it, str) and it.strip():
                    items.append({"title": it.strip()[:44], "sub": "", "status": "ok"})
            if not items:
                continue
            sc["items"] = items
        scenes.append(sc)
    if len(scenes) < 2:
        return None
    return {
        "title": str(obj.get("title") or fallback_title).strip()[:60],
        "lang": lang,
        "scenes": scenes,
    }


def _fallback_storyboard(report_md: str, title: str, lang: str) -> Dict[str, Any]:
    sections = re.split(r"^##\s+", report_md, flags=re.M)[1:]
    bullets: List[str] = []
    for sec in sections[:4]:
        for line in sec.splitlines()[1:]:
            t = re.sub(r"[*_`#>|]", "", line).strip("-• ").strip()
            if len(t) >= 10:
                bullets.append(t[:72])
            if len(bullets) >= 6:
                break
    b1 = bullets[0] if bullets else title
    b2 = bullets[1] if len(bullets) > 1 else b1
    acts = bullets[2:5] or [b1]
    if lang == "zh":
        scenes = [
            {"type": "cover", "kicker": "LOKA WORLD · 决策推演", "title": title[:22],
             "subtitle": "多智能体与蒙特卡洛推演核心解读", "watermark": "?",
             "narration": f"欢迎收看本篇推演解读：{title}。我们用模拟结果帮你看清关键取舍。"},
            {"type": "chain", "kicker": "核心发现", "title": "这次推演最关键的结论",
             "items": [{"title": b1[:36], "sub": "", "stat": "01", "highlight": False},
                       {"title": b2[:36], "sub": "", "stat": "02", "highlight": True}],
             "narration": f"先看核心发现：{b1}。同时，{b2}。"},
            {"type": "checklist", "kicker": "行动清单", "title": "做决定前，先核实这几件事",
             "items": [{"title": a[:36], "sub": "", "status": "ok"} for a in acts[:3]],
             "narration": "在做最终决定前，建议重点核实屏幕上的这几项关键条件。感谢观看。"},
        ]
    else:
        scenes = [
            {"type": "cover", "kicker": "LOKA WORLD · BRIEF", "title": title[:36],
             "subtitle": "Key takeaways from multi-agent simulation", "watermark": "?",
             "narration": f"Here is the executive briefing for {title}."},
            {"type": "chain", "kicker": "KEY FINDINGS", "title": "What the simulation shows",
             "items": [{"title": b1[:42], "sub": "", "stat": "01", "highlight": False},
                       {"title": b2[:42], "sub": "", "stat": "02", "highlight": True}],
             "narration": f"First, {b1}. In addition, {b2}."},
            {"type": "checklist", "kicker": "NEXT STEPS", "title": "Verify before deciding",
             "items": [{"title": a[:42], "sub": "", "status": "ok"} for a in acts[:3]],
             "narration": "Before making your final call, verify these key conditions first."},
        ]
    return {"title": title[:60], "lang": lang, "scenes": scenes}


def generate_storyboard(report_md: str, complete_fn: Optional[CompleteFn] = None) -> Dict[str, Any]:
    core_md, exhibits, title = _clean_report_for_script(report_md)
    lang = _detect_lang(core_md or title)
    if complete_fn is None:
        try:
            from .llm_adapter import complete as _c
            complete_fn = lambda s, u: _c(s, u, temperature=0.35, max_tokens=2400)  # noqa: E731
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
                sb = _sanitize_storyboard(parsed, title, lang)
                if sb:
                    return sb
        except Exception as e:
            logger.warning(f"report_video: storyboard LLM failed, using fallback: {e}")
    return _fallback_storyboard(core_md, title, lang)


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
    limit = 22 if lang == "zh" else 54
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


def synthesize_audio(storyboard: Dict[str, Any], work_dir: Path,
                     voice: Optional[str] = None) -> Tuple[Path, float]:
    lang = storyboard.get("lang") or "zh"
    voices = list(DEFAULT_VOICES.get(lang, DEFAULT_VOICES["en"]))
    if voice:
        voices = [voice] + [v for v in voices if v != voice]
    rate = "+5%" if lang == "zh" else "+2%"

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

    padded_wavs: List[Path] = []
    t_cursor = 0.0
    for idx, (sc, (mp3, cues)) in enumerate(zip(storyboard["scenes"], scene_files)):
        audio_dur = _probe_duration(mp3)
        scene_dur = round(max(2.6, audio_dur + SCENE_PAD_S), 3)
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


# ──────────────────────────────────────── 3D Studio-Lit HTML/CSS Templates ──

def build_player_html(storyboard: Dict[str, Any], total_duration_s: float) -> str:
    """1280x720 3D perspective studio-lit stage inspired by wallstreet-explainer."""
    payload_json = json.dumps({
        "title": storyboard["title"],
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
    background: #101320;
    color: #F4F6FB;
    font-family: "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", "Inter", -apple-system, sans-serif;
    -webkit-font-smoothing: antialiased;
  }}
  .stage {{
    position: relative;
    width: {VIDEO_WIDTH}px;
    height: {VIDEO_HEIGHT}px;
    background:
      radial-gradient(880px 520px at 50% 8%, rgba(129, 140, 248, 0.24), transparent 64%),
      radial-gradient(620px 420px at 84% 78%, rgba(45, 212, 191, 0.14), transparent 66%),
      radial-gradient(560px 380px at 14% 72%, rgba(251, 146, 60, 0.10), transparent 66%),
      linear-gradient(168deg, #1A1F35 0%, #121626 52%, #0B0E1A 100%);
    padding: 44px 72px 104px 72px;
    display: flex;
    flex-direction: column;
    perspective: 1150px;
  }}
  /* Subtle studio light beam + vignette */
  .beam {{
    position: absolute;
    inset: 0;
    background:
      linear-gradient(125deg, rgba(255,255,255,0.05) 0%, transparent 32%, rgba(255,255,255,0.025) 56%, transparent 78%),
      radial-gradient(ellipse at center, transparent 58%, rgba(4, 6, 14, 0.62) 100%);
    pointer-events: none;
  }}
  .progress-rail {{
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 4px;
    background: rgba(255,255,255,0.09);
    z-index: 20;
  }}
  .progress-fill {{
    height: 100%;
    width: 0%;
    background: linear-gradient(90deg, #818CF8, #38BDF8, #34D399);
    box-shadow: 0 0 12px rgba(129,140,248,0.8);
  }}
  .topbar {{
    position: relative;
    z-index: 5;
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 18px;
  }}
  .kicker-pill {{
    font-size: 15px;
    font-weight: 700;
    letter-spacing: 0.10em;
    color: #A5B4FC;
    text-transform: uppercase;
  }}
  .counter {{
    font-size: 14px;
    font-weight: 700;
    letter-spacing: 0.14em;
    color: rgba(226,232,240,0.55);
  }}
  .scene-title {{
    position: relative;
    z-index: 5;
    font-size: 38px;
    font-weight: 900;
    letter-spacing: -0.02em;
    color: #FFFFFF;
    text-shadow: 0 6px 24px rgba(0,0,0,0.45);
    margin-bottom: 24px;
  }}
  .body {{
    position: relative;
    z-index: 5;
    flex: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    transform-style: preserve-3d;
  }}

  /* ── 1. COVER (3D tilted bold display + giant watermark) ── */
  .cover-wrap {{
    position: relative;
    width: 100%;
    height: 100%;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    text-align: center;
  }}
  .cover-wm {{
    position: absolute;
    font-size: 380px;
    font-weight: 900;
    line-height: 1;
    color: rgba(129, 140, 248, 0.16);
    transform: rotate(10deg) translate(160px, -10px);
    filter: drop-shadow(0 24px 50px rgba(0,0,0,0.55));
    user-select: none;
  }}
  .cover-title {{
    position: relative;
    font-size: 66px;
    font-weight: 900;
    line-height: 1.15;
    letter-spacing: -0.025em;
    max-width: 980px;
    background: linear-gradient(180deg, #FFFFFF 15%, #C7D2FE 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    filter: drop-shadow(0 14px 28px rgba(0,0,0,0.72));
    transform: rotate(-2.2deg);
    margin-bottom: 24px;
  }}
  .cover-sub {{
    position: relative;
    font-size: 22px;
    font-weight: 600;
    color: #E2E8F0;
    background: rgba(15, 20, 38, 0.62);
    border: 1px solid rgba(165, 180, 252, 0.28);
    border-radius: 999px;
    padding: 10px 28px;
    box-shadow: 0 14px 32px rgba(0,0,0,0.45);
  }}

  /* ── 2. VS (3D tilted dual cards + metallic VS orb) ── */
  .vs-stage {{
    position: relative;
    width: 100%;
    max-width: 980px;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 36px;
    perspective: 1100px;
  }}
  .vs-card {{
    flex: 1;
    min-height: 310px;
    border-radius: 26px;
    padding: 36px 34px;
    display: flex;
    flex-direction: column;
    justify-content: center;
    align-items: center;
    text-align: center;
    border-top: 2px solid rgba(255,255,255,0.28);
    border-left: 1.5px solid rgba(255,255,255,0.14);
    box-shadow: 0 32px 64px rgba(0,0,0,0.62), inset 0 1px 0 rgba(255,255,255,0.18);
  }}
  .vs-card.left {{
    background: linear-gradient(155deg, #2A2E3F 0%, #161822 100%);
    transform: rotateY(12deg) rotateZ(-2.2deg);
  }}
  .vs-card.right {{
    background: linear-gradient(155deg, #5B63B7 0%, #31377A 100%);
    transform: rotateY(-12deg) rotateZ(2.2deg);
  }}
  .vs-card.is-win {{
    background: linear-gradient(155deg, #6366F1 0%, #3730A3 55%, #1E1B4B 100%);
    box-shadow: 0 32px 72px rgba(79, 70, 229, 0.45), 0 0 0 1.5px rgba(165,180,252,0.45);
  }}
  .vs-label {{
    font-size: 24px;
    font-weight: 800;
    color: rgba(255,255,255,0.88);
    margin-bottom: 14px;
  }}
  .vs-val {{
    font-size: 62px;
    font-weight: 900;
    letter-spacing: -0.03em;
    font-variant-numeric: tabular-nums;
    color: #FFFFFF;
    text-shadow: 0 8px 20px rgba(0,0,0,0.45);
    margin-bottom: 12px;
  }}
  .vs-sub {{
    font-size: 16px;
    font-weight: 600;
    color: rgba(226,232,240,0.78);
  }}
  .vs-badge {{
    position: absolute;
    z-index: 10;
    width: 78px;
    height: 78px;
    border-radius: 50%;
    background: radial-gradient(circle at 32% 28%, #FFFFFF 0%, #94A3B8 48%, #334155 100%);
    color: #0F172A;
    font-size: 28px;
    font-weight: 900;
    display: flex;
    align-items: center;
    justify-content: center;
    box-shadow: 0 14px 36px rgba(0,0,0,0.7), 0 0 0 4px rgba(255,255,255,0.16);
  }}

  /* ── 3. COLUMNS (3D beveled vertical rising bars) ── */
  .col-stage {{
    width: 100%;
    max-width: 960px;
    height: 360px;
    display: flex;
    align-items: flex-end;
    justify-content: center;
    gap: 44px;
    padding: 36px 40px 26px;
    border-bottom: 2px solid rgba(165, 180, 252, 0.22);
    transform: rotateX(4deg) rotateZ(-0.8deg);
  }}
  .col-item {{
    flex: 1;
    max-width: 190px;
    height: 100%;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: flex-end;
  }}
  .col-val {{
    font-size: 26px;
    font-weight: 900;
    font-variant-numeric: tabular-nums;
    color: #FFFFFF;
    text-shadow: 0 4px 14px rgba(0,0,0,0.55);
    margin-bottom: 10px;
    white-space: nowrap;
  }}
  .col-bar {{
    width: 100%;
    min-height: 24px;
    border-radius: 14px 14px 4px 4px;
    border-top: 2px solid rgba(255,255,255,0.45);
    border-left: 1.5px solid rgba(255,255,255,0.22);
    box-shadow: 12px 24px 40px rgba(0,0,0,0.55), inset -10px 0 18px rgba(0,0,0,0.22);
  }}
  .col-bar.t-purple {{ background: linear-gradient(135deg, #A5B4FC 0%, #6366F1 48%, #3730A3 100%); }}
  .col-bar.t-teal   {{ background: linear-gradient(135deg, #6EE7B7 0%, #14B8A6 48%, #0F766E 100%); }}
  .col-bar.t-amber  {{ background: linear-gradient(135deg, #FDE68A 0%, #F59E0B 48%, #B45309 100%); }}
  .col-bar.t-blue   {{ background: linear-gradient(135deg, #93C5FD 0%, #3B82F6 48%, #1D4ED8 100%); }}
  .col-lbl {{
    margin-top: 14px;
    font-size: 17px;
    font-weight: 700;
    color: #CBD5E1;
    text-align: center;
  }}

  /* ── 4. CHAIN (3D stacked domino cards) ── */
  .chain-stage {{
    width: 100%;
    max-width: 920px;
    display: flex;
    flex-direction: column;
    gap: 20px;
    transform: rotateY(-5deg) rotateZ(-1.2deg);
  }}
  .chain-card {{
    display: flex;
    align-items: center;
    gap: 22px;
    padding: 22px 28px;
    border-radius: 18px;
    background: linear-gradient(135deg, rgba(45, 53, 84, 0.90) 0%, rgba(22, 27, 45, 0.94) 100%);
    border-top: 1.5px solid rgba(255,255,255,0.26);
    border-left: 1.5px solid rgba(255,255,255,0.14);
    box-shadow: 0 22px 44px rgba(0,0,0,0.58);
  }}
  .chain-card.is-hi {{
    background: linear-gradient(135deg, rgba(180, 115, 58, 0.88) 0%, rgba(92, 52, 26, 0.94) 100%);
    border-top-color: rgba(253, 224, 71, 0.55);
  }}
  .chain-num {{
    flex: 0 0 46px;
    height: 46px;
    border-radius: 12px;
    background: linear-gradient(180deg, rgba(255,255,255,0.24), rgba(255,255,255,0.06));
    border: 1px solid rgba(255,255,255,0.25);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 22px;
    font-weight: 900;
    color: #FFFFFF;
  }}
  .chain-mid {{ flex: 1; }}
  .chain-t {{ font-size: 23px; font-weight: 800; color: #FFFFFF; margin-bottom: 4px; }}
  .chain-s {{ font-size: 15px; color: rgba(226,232,240,0.78); }}
  .chain-stat {{
    font-size: 32px;
    font-weight: 900;
    font-variant-numeric: tabular-nums;
    color: #FDE68A;
    text-shadow: 0 4px 12px rgba(0,0,0,0.45);
  }}

  /* ── 5. GAUGE (3D glowing donut ring) ── */
  .gauge-stage {{
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 56px;
    width: 100%;
    max-width: 960px;
  }}
  .gauge-ring {{
    position: relative;
    width: 280px;
    height: 280px;
    display: flex;
    align-items: center;
    justify-content: center;
    filter: drop-shadow(0 24px 44px rgba(0,0,0,0.65));
  }}
  .gauge-center {{
    position: absolute;
    text-align: center;
  }}
  .gauge-pct {{
    font-size: 62px;
    font-weight: 900;
    font-variant-numeric: tabular-nums;
    color: #FFFFFF;
    line-height: 1;
  }}
  .gauge-sub {{
    margin-top: 8px;
    font-size: 15px;
    font-weight: 700;
    color: #FDE68A;
  }}
  .gauge-info {{
    max-width: 460px;
  }}
  .gauge-cap {{
    font-size: 26px;
    font-weight: 800;
    line-height: 1.4;
    color: #F8FAFC;
  }}

  /* ── 6. CHECKLIST (3D glass verdict pills) ── */
  .chk-stage {{
    width: 100%;
    max-width: 920px;
    display: flex;
    flex-direction: column;
    gap: 18px;
    transform: rotateY(4deg) rotateZ(-0.8deg);
  }}
  .chk-card {{
    display: flex;
    align-items: center;
    gap: 20px;
    padding: 20px 28px;
    border-radius: 18px;
    background: linear-gradient(135deg, rgba(38, 46, 74, 0.90) 0%, rgba(19, 23, 39, 0.95) 100%);
    border-top: 1.5px solid rgba(255,255,255,0.24);
    border-left: 1.5px solid rgba(255,255,255,0.12);
    box-shadow: 0 20px 42px rgba(0,0,0,0.56);
  }}
  .chk-dot {{
    flex: 0 0 38px;
    height: 38px;
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 20px;
    font-weight: 900;
    color: #06281E;
    background: radial-gradient(circle at 30% 30%, #A7F3D0, #10B981);
    box-shadow: 0 0 20px rgba(16, 185, 129, 0.65);
  }}
  .chk-dot.warn {{
    color: #422006;
    background: radial-gradient(circle at 30% 30%, #FDE68A, #F59E0B);
    box-shadow: 0 0 20px rgba(245, 158, 11, 0.65);
  }}
  .chk-t {{ font-size: 22px; font-weight: 800; color: #FFFFFF; margin-bottom: 3px; }}
  .chk-s {{ font-size: 15px; color: #CBD5E1; }}

  /* ── Cinema subtitle bar ── */
  .caption-bar {{
    position: absolute;
    left: 64px; right: 64px; bottom: 26px;
    z-index: 15;
    text-align: center;
  }}
  .caption-text {{
    display: inline-block;
    padding: 8px 22px;
    border-radius: 10px;
    background: rgba(8, 11, 20, 0.72);
    border: 1px solid rgba(255,255,255,0.12);
    font-size: 22px;
    font-weight: 700;
    line-height: 1.35;
    color: #FFFFFF;
    text-shadow: 0 2px 8px rgba(0,0,0,0.85);
    box-shadow: 0 10px 26px rgba(0,0,0,0.45);
  }}
</style>
</head>
<body>
  <div class="stage">
    <div class="progress-rail"><div class="progress-fill" id="prog"></div></div>
    <div class="beam"></div>
    <div class="topbar">
      <div class="kicker-pill" id="kicker">LOKA WORLD</div>
      <div class="counter" id="counter">01 / 01</div>
    </div>
    <div class="scene-title" id="stitle"></div>
    <div class="body" id="body"></div>
    <div class="caption-bar"><span class="caption-text" id="caption"></span></div>
  </div>
<script>
const DATA = {payload_json};
const kickerEl = document.getElementById('kicker');
const counterEl = document.getElementById('counter');
const titleEl = document.getElementById('stitle');
const bodyEl = document.getElementById('body');
const captionEl = document.getElementById('caption');
const progEl = document.getElementById('prog');
let lastIdx = -1;

function esc(s) {{
  return String(s || '').replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]));
}}
function easeOut(x) {{
  const t = Math.max(0, Math.min(1, x));
  return 1 - Math.pow(1 - t, 3);
}}

function renderScene(sc) {{
  kickerEl.textContent = sc.kicker || 'LOKA WORLD';
  if (sc.type === 'cover') {{
    titleEl.style.display = 'none';
    bodyEl.innerHTML = `
      <div class="cover-wrap">
        <div class="cover-wm anim" data-d="0">${{esc(sc.watermark || '?')}}</div>
        <div class="cover-title anim" data-d="0.06">${{esc(sc.title)}}</div>
        ${{sc.subtitle ? `<div class="cover-sub anim" data-d="0.18">${{esc(sc.subtitle)}}</div>` : ''}}
      </div>`;
  }} else if (sc.type === 'vs') {{
    titleEl.style.display = 'block';
    titleEl.textContent = sc.title || '';
    const L = sc.left || {{}}, R = sc.right || {{}};
    bodyEl.innerHTML = `
      <div class="vs-stage">
        <div class="vs-card left ${{L.win ? 'is-win' : ''}} anim" data-d="0.08">
          <div class="vs-label">${{esc(L.label)}}</div>
          <div class="vs-val">${{esc(L.value)}}</div>
          <div class="vs-sub">${{esc(L.sub)}}</div>
        </div>
        <div class="vs-badge anim" data-d="0.22">VS</div>
        <div class="vs-card right ${{R.win ? 'is-win' : ''}} anim" data-d="0.14">
          <div class="vs-label">${{esc(R.label)}}</div>
          <div class="vs-val">${{esc(R.value)}}</div>
          <div class="vs-sub">${{esc(R.sub)}}</div>
        </div>
      </div>`;
  }} else if (sc.type === 'columns') {{
    titleEl.style.display = 'block';
    titleEl.textContent = sc.title || '';
    const items = sc.items || [];
    const maxV = Math.max(1e-9, ...items.map(it => Math.abs(Number(it.value) || 0)));
    const cols = items.map((it, i) => {{
      const h = Math.max(18, Math.round((Math.abs(Number(it.value) || 0) / maxV) * 230));
      return `
        <div class="col-item anim" data-d="${{(0.08 + i * 0.10).toFixed(2)}}">
          <div class="col-val">${{esc(it.display)}}</div>
          <div class="col-bar t-${{esc(it.tone || 'purple')}}" data-h="${{h}}" data-d="${{(0.12 + i * 0.10).toFixed(2)}}" style="height:20px"></div>
          <div class="col-lbl">${{esc(it.label)}}</div>
        </div>`;
    }}).join('');
    bodyEl.innerHTML = `<div class="col-stage">${{cols}}</div>`;
  }} else if (sc.type === 'chain') {{
    titleEl.style.display = 'block';
    titleEl.textContent = sc.title || '';
    const rows = (sc.items || []).map((it, i) => `
      <div class="chain-card ${{it.highlight ? 'is-hi' : ''}} anim" data-d="${{(0.08 + i * 0.12).toFixed(2)}}">
        <div class="chain-num">${{i + 1}}</div>
        <div class="chain-mid">
          <div class="chain-t">${{esc(it.title)}}</div>
          ${{it.sub ? `<div class="chain-s">${{esc(it.sub)}}</div>` : ''}}
        </div>
        ${{it.stat ? `<div class="chain-stat">${{esc(it.stat)}}</div>` : ''}}
      </div>`).join('');
    bodyEl.innerHTML = `<div class="chain-stage">${{rows}}</div>`;
  }} else if (sc.type === 'gauge') {{
    titleEl.style.display = 'block';
    titleEl.textContent = sc.title || '';
    const pct = Math.max(0, Math.min(100, Number(sc.percent) || 0));
    const C = 2 * Math.PI * 108;
    bodyEl.innerHTML = `
      <div class="gauge-stage">
        <div class="gauge-ring anim" data-d="0.06">
          <svg width="280" height="280" viewBox="0 0 280 280">
            <defs>
              <linearGradient id="gGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stop-color="#FDE68A"/>
                <stop offset="55%" stop-color="#F59E0B"/>
                <stop offset="100%" stop-color="#EA580C"/>
              </linearGradient>
            </defs>
            <circle cx="140" cy="140" r="108" fill="rgba(15,20,38,0.65)" stroke="rgba(148,163,184,0.22)" stroke-width="26"/>
            <circle id="gArc" cx="140" cy="140" r="108" fill="none" stroke="url(#gGrad)" stroke-width="26" stroke-linecap="round"
                    stroke-dasharray="${{C.toFixed(1)}}" stroke-dashoffset="${{C.toFixed(1)}}"
                    data-c="${{C.toFixed(1)}}" data-pct="${{pct}}" transform="rotate(-90 140 140)"/>
          </svg>
          <div class="gauge-center">
            <div class="gauge-pct" id="gNum">0%</div>
            <div class="gauge-sub">${{esc(sc.label)}}</div>
          </div>
        </div>
        ${{sc.caption ? `<div class="gauge-info anim" data-d="0.22"><div class="gauge-cap">${{esc(sc.caption)}}</div></div>` : ''}}
      </div>`;
  }} else if (sc.type === 'checklist') {{
    titleEl.style.display = 'block';
    titleEl.textContent = sc.title || '';
    const rows = (sc.items || []).map((it, i) => `
      <div class="chk-card anim" data-d="${{(0.08 + i * 0.12).toFixed(2)}}">
        <div class="chk-dot ${{it.status === 'warn' ? 'warn' : ''}}">${{it.status === 'warn' ? '!' : '✓'}}</div>
        <div>
          <div class="chk-t">${{esc(it.title)}}</div>
          ${{it.sub ? `<div class="chk-s">${{esc(it.sub)}}</div>` : ''}}
        </div>
      </div>`).join('');
    bodyEl.innerHTML = `<div class="chk-stage">${{rows}}</div>`;
  }}
}}

window.__seek = function(tSec) {{
  const total = Math.max(0.1, DATA.totalDuration || 1);
  const clamped = Math.max(0, Math.min(total - 0.001, tSec));
  progEl.style.width = ((clamped / total) * 100).toFixed(2) + '%';

  let idx = DATA.scenes.length - 1;
  for (let i = 0; i < DATA.scenes.length; i++) {{
    if (clamped < DATA.scenes[i].end_s) {{ idx = i; break; }}
  }}
  const sc = DATA.scenes[idx];
  if (idx !== lastIdx) {{
    lastIdx = idx;
    counterEl.textContent = String(idx + 1).padStart(2, '0') + ' / ' + String(DATA.scenes.length).padStart(2, '0');
    renderScene(sc);
  }}
  const localT = Math.max(0, clamped - sc.start_s);
  const fadeOut = Math.max(0, Math.min(1, (sc.duration_s - localT) / 0.25));
  titleEl.style.opacity = (easeOut(localT / 0.35) * fadeOut).toFixed(3);

  bodyEl.querySelectorAll('.anim').forEach(el => {{
    const d = parseFloat(el.dataset.d || '0');
    const p = easeOut((localT - d) / 0.45);
    el.style.opacity = (p * fadeOut).toFixed(3);
  }});
  bodyEl.querySelectorAll('.col-bar').forEach(el => {{
    const d = parseFloat(el.dataset.d || '0');
    const h = parseFloat(el.dataset.h || '60');
    const p = easeOut((localT - d) / 0.65);
    el.style.height = Math.max(16, h * p).toFixed(1) + 'px';
  }});
  const arc = document.getElementById('gArc');
  if (arc) {{
    const C = parseFloat(arc.dataset.c);
    const pct = parseFloat(arc.dataset.pct);
    const p = easeOut((localT - 0.10) / 0.85);
    arc.setAttribute('stroke-dashoffset', (C * (1 - (pct / 100) * p)).toFixed(1));
    const num = document.getElementById('gNum');
    if (num) num.textContent = Math.round(pct * p) + '%';
  }}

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
  captionEl.style.display = capText ? 'inline-block' : 'none';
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
                    pct = 38 + int(56 * (frame + 1) / total_frames)
                    progress_cb(pct, f"Rendering frames ({frame + 1}/{total_frames})")
            browser.close()
        proc.stdin.close()
        stderr = proc.stderr.read().decode("utf-8", errors="ignore") if proc.stderr else ""
        rc = proc.wait(timeout=180)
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
                          voice: Optional[str] = None,
                          complete_fn: Optional[CompleteFn] = None,
                          progress_cb: Optional[ProgressFn] = None) -> Dict[str, Any]:
    out_mp4 = project_dir / VIDEO_FILENAME
    meta_path = project_dir / META_FILENAME
    if out_mp4.exists() and not force and meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("status") == "done":
                return meta
        except Exception:
            pass

    report_path = project_dir / "05c_report.md"
    if not report_path.exists():
        raise FileNotFoundError("05c_report.md not found")

    ok, err = check_dependencies()
    if not ok:
        raise RuntimeError(err)

    report_md = report_path.read_text(encoding="utf-8")
    t0 = time.time()

    if progress_cb:
        progress_cb(10, "Writing video storyboard...")
    storyboard = generate_storyboard(report_md, complete_fn=complete_fn)

    with tempfile.TemporaryDirectory(prefix="loka_vid_") as tmp:
        work = Path(tmp)
        if progress_cb:
            progress_cb(22, "Synthesizing voiceover (edge-tts)...")
        master_wav, total_dur = synthesize_audio(storyboard, work, voice=voice)

        if progress_cb:
            progress_cb(35, "Building 3D visual scenes...")
        html_path = work / "deck.html"
        html_path.write_text(build_player_html(storyboard, total_dur), encoding="utf-8")

        render_video_mp4(html_path, master_wav, total_dur, out_mp4, progress_cb=progress_cb)

    meta = {
        "status": "done",
        "progress": 100,
        "stage": "Ready",
        "title": storyboard["title"],
        "lang": storyboard.get("lang") or "zh",
        "duration_s": total_dur,
        "scenes": len(storyboard["scenes"]),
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
    if out_mp4.exists() and meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("status") == "done":
                return meta
        except Exception:
            pass
    if job:
        return job
    ok, err = check_dependencies()
    return {"status": "idle", "progress": 0, "stage": "", "available": ok, **({"error": err} if not ok else {})}


def start_video_job(project_id: str, project_dir: Path, *, force: bool = False,
                    voice: Optional[str] = None) -> Dict[str, Any]:
    ok, err = check_dependencies()
    if not ok:
        return {"status": "error", "progress": 0, "stage": "Unavailable", "error": err}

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
            _update(6, "Starting video pipeline...")
            try:
                meta = generate_report_video(
                    project_dir,
                    force=force,
                    voice=voice,
                    progress_cb=lambda pct, st: _update(pct, st),
                )
                _update(100, "Ready", status="done", extra=meta)
            except Exception as e:
                logger.exception(f"report_video failed for {project_id}: {e}")
                _update(0, "Failed", status="error", extra={"error": str(e)[:300]})

    threading.Thread(target=_worker, name=f"report-video-{project_id}", daemon=True).start()
    return dict(state)
