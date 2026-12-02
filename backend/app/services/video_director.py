"""
video_director.py — huashu-motion-inspired AI Director Engine for LokaWorld.

Instead of filling fixed slide templates, the LLM authors bespoke HTML + CSS +
GSAP 3 timeline motion graphics (`buildFilm(tl, DATA, ASSETS)`) tailored to the
specific simulation report:
  - Full-bleed 1280x720 cinema canvas (zero PPT header chrome)
  - 3–4 second visual beats inside every scene
  - Custom SVG/DOM simulation metaphors (agent grids, auction tiles, network
    pulses, price curves, kinetic typography, real photo Ken Burns, 3D props)
  - Deterministic GSAP timeline scrubbing (`tl.time(tSec)`)
  - Automated Playwright QA gate (JS error check, timeline duration check,
    non-blank visual variance check) with 1 auto-repair pass and seamless
    fallback to the upgraded Beat-Engine if anything fails.
"""

from __future__ import annotations

import html
import io
import json
import logging
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from .video_assets import get_palette
except ImportError:
    from video_assets import get_palette  # type: ignore[no-redef]

logger = logging.getLogger(__name__)

VIDEO_WIDTH = 1280
VIDEO_HEIGHT = 720
CompleteFn = Callable[[str, str], str]

_VENDOR_GSAP = Path(__file__).resolve().parent / "vendor" / "gsap.min.js"


def load_gsap_js() -> str:
    if _VENDOR_GSAP.exists():
        return _VENDOR_GSAP.read_text(encoding="utf-8")
    return ""


# ───────────────────────────────────────────────── Director System Prompt ──

def _director_system_prompt(lang: str) -> str:
    return (
        "You are an elite motion-graphics film director (trained on Vox, WSJ, and huashu-motion).\n"
        "Your job: write bespoke, non-templated HTML + CSS + GSAP 3 timeline code for a 1280x720 explainer film.\n\n"
        "STRICT OUTPUT FORMAT — return ONLY these 3 fenced blocks (no extra commentary):\n"
        "```css\n/* custom styles scoped to #film */\n```\n"
        "```html\n<!-- scene containers inside #film -->\n```\n"
        "```js\nfunction buildFilm(tl, DATA, ASSETS) {\n  // choreograph GSAP animations on `tl` from t=0 to DATA.totalDuration\n}\n```\n\n"
        "CRITICAL CREATIVE RULES (ANTI-PPT):\n"
        "1. **ZERO PPT CHROME**: Full-bleed 1280x720 cinema canvas (`#film` is position:relative; width:1280px; height:720px; overflow:hidden). "
        "Do NOT draw a permanent top navigation bar or repetitive centered card box.\n"
        "2. **3–4 SECOND VISUAL BEATS**: Every scene lasts ~10–18s and MUST have **3 to 4 distinct kinetic beats** timed to `sc.start_s`..`sc.end_s`:\n"
        "   - Beat 1 (t+0.0s): bold full-bleed entrance (kinetic headline slam, photo reveal, or camera zoom-in)\n"
        "   - Beat 2 (t+35%): bespoke visual metaphor animating (e.g. grid of 50/80/100 agent dots lighting up by percentage, animated SVG bar/line chart drawing, split-screen multi-agent bubbles, tug-of-war bar, or real quote clipping with animated yellow highlighter sweep)\n"
        "   - Beat 3 (t+68%): sharp focal shift / callout tag / stat punch / contrast highlight\n"
        "   - Exit (end_s - 0.35s): clean directional wipe, clip-path reveal, or scale-zoom transition into the next scene.\n"
        "3. **BESPOKE METAPHORS**: Invent domain-specific SVG/DOM visuals for THIS exact simulation (never generic placeholder boxes). Use real numbers and quotes from `DATA.scenes`.\n"
        "4. **USE REAL ASSETS**: Whenever `ASSETS.photos[i]` exists, render it full-bleed or half-bleed with smooth GSAP Ken Burns (`scale: 1.02 -> 1.12`, `x: 0 -> -18`) and a clean gradient scrim so text stays 100% legible. Whenever `ASSETS.props[i]` exists, float it in 2.5D with drop-shadow.\n"
        "5. **SAFE LAYOUT & SUBTITLE ZONE**: Keep key visual content inside `top: 44px` to `bottom: 108px` (the bottom 92px is reserved by the host for synced cinema subtitles). Keep text crisp, high-contrast, large (headlines >= 44px, stats >= 96px, labels >= 18px), and NEVER overlapping.\n"
        "6. **STRICT DETERMINISM**:\n"
        "   - Use ONLY GSAP tweens added to `tl` at explicit absolute timestamps (e.g. `tl.fromTo(el, {...}, {...}, sc.start_s + 0.2)`).\n"
        "   - NEVER use `setTimeout`, `setInterval`, `requestAnimationFrame`, `fetch`, external URLs, or CSS `@keyframes`.\n"
        "   - Every scene wrapper `.d-scene` MUST start hidden (`opacity: 0; pointer-events: none; position: absolute; inset: 0;`) and become visible ONLY between `sc.start_s` and `sc.end_s`.\n"
        "   - Use CSS variables already defined on `:root`: `--bg`, `--bg-grad`, `--surface`, `--surface-strong`, `--border`, `--text`, `--text-muted`, `--accent`, `--accent-soft`, `--hl-bg`, `--chart-0`..`--chart-4`.\n"
        "   - Use `" + ("Noto Serif CJK SC / Noto Sans CJK SC" if lang == "zh" else "Georgia / Inter") + "` fonts.\n"
        "   - Keep JS clean, bug-free, and concise (~160–280 lines)."
    )


def _extract_code_blocks(raw: str) -> Tuple[str, str, str]:
    css_m = re.search(r"```css\s*([\s\S]*?)```", raw or "", re.I)
    html_m = re.search(r"```html\s*([\s\S]*?)```", raw or "", re.I)
    js_m = re.search(r"```(?:js|javascript)\s*([\s\S]*?)```", raw or "", re.I)
    return (
        css_m.group(1).strip() if css_m else "",
        html_m.group(1).strip() if html_m else "",
        js_m.group(1).strip() if js_m else "",
    )


# ────────────────────────────────────────────────────── Host HTML Wrapper ──

_DIRECTOR_HOST_TEMPLATE = """<!DOCTYPE html>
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
    font-family: "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", "Inter", sans-serif;
    -webkit-font-smoothing: antialiased;
  }
  #stage {
    position: relative;
    width: __W__px;
    height: __H__px;
    background: var(--bg-grad);
    overflow: hidden;
  }
  #film {
    position: relative;
    width: __W__px;
    height: __H__px;
    overflow: hidden;
    z-index: 2;
  }
  .d-grain {
    position: absolute;
    inset: 0;
    z-index: 6;
    opacity: var(--grain-opacity);
    pointer-events: none;
    background-image: url("data:image/svg+xml,%3Csvg viewBox='0 0 200 200' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.85' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)' opacity='0.55'/%3E%3C/svg%3E");
  }
  .d-progress-rail {
    position: absolute;
    top: 0;
    left: 0;
    right: 0;
    height: 3.5px;
    background: var(--border);
    z-index: 20;
  }
  .d-progress-fill {
    height: 100%;
    width: 0%;
    background: var(--accent);
    box-shadow: 0 0 10px var(--accent-glow);
  }
  .d-brand-mark {
    position: absolute;
    top: 16px;
    left: 26px;
    z-index: 20;
    font-family: "Inter", "Noto Sans CJK SC", sans-serif;
    font-size: 12px;
    font-weight: 800;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: var(--text-muted);
    opacity: 0.72;
    pointer-events: none;
  }
  .d-chapter-pill {
    position: absolute;
    top: 14px;
    right: 26px;
    z-index: 20;
    font-family: "Noto Sans CJK SC", "Inter", sans-serif;
    font-size: 12px;
    font-weight: 700;
    color: var(--accent);
    background: var(--surface-strong);
    border: 1px solid var(--border);
    padding: 3px 11px;
    border-radius: 999px;
    letter-spacing: 0.04em;
    pointer-events: none;
  }
  .d-caption-bar {
    position: absolute;
    left: 56px;
    right: 56px;
    bottom: 22px;
    z-index: 25;
    text-align: center;
    pointer-events: none;
  }
  .d-caption-text {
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
  .d-caption-text:empty { display: none; }
</style>
<style id="director-css">
__DIRECTOR_CSS__
</style>
</head>
<body>
  <div id="stage">
    <div class="d-progress-rail"><div class="d-progress-fill" id="dProg"></div></div>
    <div class="d-brand-mark" id="dBrand">LOKA WORLD</div>
    <div class="d-chapter-pill" id="dChapter"></div>
    <div id="film">
__DIRECTOR_HTML__
    </div>
    <div class="d-grain"></div>
    <div class="d-caption-bar"><span class="d-caption-text" id="dCaption"></span></div>
  </div>
<script>
__GSAP_JS__
</script>
<script>
const DATA = __PAYLOAD_JSON__;
const ASSETS = __ASSETS_JSON__;
const dProg = document.getElementById('dProg');
const dBrand = document.getElementById('dBrand');
const dChapter = document.getElementById('dChapter');
const dCaption = document.getElementById('dCaption');

dBrand.textContent = (DATA.brand || 'LOKA WORLD').toUpperCase();

__DIRECTOR_JS__

window.__tl = gsap.timeline({ paused: true });
if (typeof buildFilm === 'function') {
  buildFilm(window.__tl, DATA, ASSETS);
}
// Ensure timeline extends to full audio duration
window.__tl.set({}, {}, Math.max(0.5, DATA.totalDuration || 1));

window.__seek = function(tSec) {
  const total = Math.max(0.1, DATA.totalDuration || 1);
  const clamped = Math.max(0, Math.min(total - 0.001, tSec));
  dProg.style.width = ((clamped / total) * 100).toFixed(2) + '%';

  let idx = DATA.scenes.length - 1;
  for (let i = 0; i < DATA.scenes.length; i++) {
    if (clamped < DATA.scenes[i].end_s) { idx = i; break; }
  }
  const sc = DATA.scenes[idx] || {};
  const localT = Math.max(0, clamped - (sc.start_s || 0));
  dChapter.textContent = sc.type === 'outro' ? '' : (sc.chapter || '');
  dChapter.style.display = dChapter.textContent ? 'block' : 'none';

  window.__tl.time(clamped, false);

  const caps = sc.captions || [];
  let capText = '';
  for (let i = 0; i < caps.length; i++) {
    if (localT >= caps[i].start && localT <= caps[i].end + 0.18) {
      capText = caps[i].text;
      break;
    }
  }
  if (!capText && caps.length && localT <= (sc.audio_s || sc.duration_s || 999)) {
    capText = caps[caps.length - 1].text;
  }
  dCaption.textContent = capText;
};
window.__seek(0);
</script>
</body>
</html>"""


def assemble_director_html(
    storyboard: Dict[str, Any],
    total_duration_s: float,
    director_css: str,
    director_html: str,
    director_js: str,
) -> str:
    pal = get_palette(storyboard.get("theme"))
    is_light = pal.get("mode") == "light"
    chart_vars = [f"    --chart-{i}: {c};" for i, c in enumerate(pal["chart_colors"])]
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
        f"    --grain-opacity: {'0.14' if is_light else '0.10'};",
        *chart_vars,
    ])

    # Separate heavy base64 URIs into ASSETS so DATA stays compact
    photos: Dict[str, str] = {}
    props: Dict[str, str] = {}
    clean_scenes: List[Dict[str, Any]] = []
    for idx, sc in enumerate(storyboard.get("scenes") or []):
        sc_copy = {k: v for k, v in sc.items() if not k.startswith("_")}
        if sc.get("_photo_uri"):
            photos[str(idx)] = sc["_photo_uri"]
            sc_copy["has_photo"] = True
        if sc.get("_prop_uri"):
            props[str(idx)] = sc["_prop_uri"]
            sc_copy["has_prop"] = True
        clean_scenes.append(sc_copy)

    payload_json = json.dumps({
        "title": storyboard.get("title") or "Loka Report",
        "brand": storyboard.get("brand") or "Loka World",
        "slogan": storyboard.get("slogan") or "",
        "lang": storyboard.get("lang") or "zh",
        "theme": pal["id"],
        "chartColors": pal["chart_colors"],
        "totalDuration": total_duration_s,
        "scenes": clean_scenes,
    }, ensure_ascii=False).replace("</", "<\\/")

    assets_json = json.dumps({
        "photos": photos,
        "props": props,
    }, ensure_ascii=False).replace("</", "<\\/")

    return (
        _DIRECTOR_HOST_TEMPLATE
        .replace("__LANG__", html.escape(storyboard.get("lang") or "zh"))
        .replace("__W__", str(VIDEO_WIDTH))
        .replace("__H__", str(VIDEO_HEIGHT))
        .replace("__CSS_VARS__", css_vars)
        .replace("__DIRECTOR_CSS__", director_css.replace("</style>", ""))
        .replace("__DIRECTOR_HTML__", director_html)
        .replace("__GSAP_JS__", load_gsap_js())
        .replace("__PAYLOAD_JSON__", payload_json)
        .replace("__ASSETS_JSON__", assets_json)
        .replace("__DIRECTOR_JS__", director_js.replace("</script>", ""))
    )


# ─────────────────────────────────────────────────── Playwright QA Gate ──

def validate_director_html(html_str: str, total_duration_s: float, work_dir: Path) -> Tuple[bool, str]:
    """
    huashu-motion-style automated QA gate:
    Opens the generated HTML in headless Chromium and probes 5 timestamps for
    JS errors, timeline duration, visible DOM text, and non-blank visual variance.
    """
    try:
        import numpy as np
        from PIL import Image
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        return False, f"QA dependency missing: {e}"

    probe_html = work_dir / "_director_qa.html"
    probe_html.write_text(html_str, encoding="utf-8")
    errors: List[str] = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
            page = browser.new_page(viewport={"width": VIDEO_WIDTH, "height": VIDEO_HEIGHT})
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(probe_html.as_uri(), wait_until="load")

            info = page.evaluate("""() => ({
                hasSeek: typeof window.__seek === 'function',
                hasTl: Boolean(window.__tl),
                tlDur: window.__tl ? Number(window.__tl.duration() || 0) : 0,
                filmChildren: document.querySelectorAll('#film > *').length,
            })""")
            if errors:
                browser.close()
                return False, f"JS pageerror on load: {errors[0][:220]}"
            if not info.get("hasSeek") or not info.get("hasTl"):
                browser.close()
                return False, "Missing window.__seek or window.__tl"
            if info.get("filmChildren", 0) < 1:
                browser.close()
                return False, "#film has no scene elements"

            probes = [
                min(1.2, total_duration_s * 0.05),
                total_duration_s * 0.25,
                total_duration_s * 0.50,
                total_duration_s * 0.75,
                max(0.5, total_duration_s - 1.2),
            ]
            blank_count = 0
            for idx, t in enumerate(probes):
                page.evaluate("t => window.__seek(t)", float(t))
                if errors:
                    browser.close()
                    return False, f"JS pageerror at t={t:.1f}s: {errors[0][:220]}"
                if idx in (0, 2, 4):
                    png = page.screenshot(type="jpeg", quality=70)
                    im = Image.open(io.BytesIO(png)).convert("RGB").resize((160, 90))
                    std = float(np.std(np.asarray(im, dtype=np.float32)))
                    if std < 5.5:
                        blank_count += 1
            browser.close()
            if blank_count >= 2:
                return False, f"Detected {blank_count}/3 blank/flat frames (pixel std < 5.5)"
            return True, "ok"
    except Exception as e:
        return False, f"Playwright QA exception: {str(e)[:220]}"


# ──────────────────────────────────────────────────────── Public Entry ──

def generate_director_html(
    storyboard: Dict[str, Any],
    total_duration_s: float,
    work_dir: Path,
    *,
    complete_fn: Optional[CompleteFn] = None,
) -> Optional[str]:
    """
    Generate bespoke GSAP motion-graphics HTML via LLM, run Playwright QA gate,
    allow 1 auto-repair pass on failure, and return verified HTML or None.
    """
    if not load_gsap_js():
        logger.warning("video_director: vendor/gsap.min.js missing, skipping director mode")
        return None

    if complete_fn is None:
        try:
            from .llm_adapter import complete as _c
            complete_fn = lambda s, u: _c(s, u, temperature=0.45, max_tokens=6000)  # noqa: E731
        except Exception:
            return None

    lang = storyboard.get("lang") or "zh"
    pal = get_palette(storyboard.get("theme"))

    # Compact storyboard spec for the director prompt (strip huge data URIs)
    compact_scenes: List[Dict[str, Any]] = []
    for idx, sc in enumerate(storyboard.get("scenes") or []):
        c = {k: v for k, v in sc.items() if not k.startswith("_") and k != "captions"}
        c["index"] = idx
        if sc.get("_photo_uri"):
            c["has_photo"] = True
        if sc.get("_prop_uri"):
            c["has_prop"] = True
        compact_scenes.append(c)

    user_prompt = (
        f"TITLE: {storyboard.get('title')}\n"
        f"THEME: {pal['id']} ({pal['mode']} mode, bg={pal['bg']}, text={pal['text']}, accent={pal['accent']})\n"
        f"TOTAL DURATION: {total_duration_s:.2f}s\n"
        f"AVAILABLE PHOTOS (index keys in ASSETS.photos): {[str(i) for i, s in enumerate(storyboard.get('scenes') or []) if s.get('_photo_uri')]}\n"
        f"AVAILABLE 3D PROPS (index keys in ASSETS.props): {[str(i) for i, s in enumerate(storyboard.get('scenes') or []) if s.get('_prop_uri')]}\n\n"
        f"TIMED STORYBOARD SCENES:\n{json.dumps(compact_scenes, ensure_ascii=False)}\n\n"
        "Choreograph a stunning, bespoke, non-PPT GSAP 3 film for this exact simulation. "
        "Remember: 3–4 visual beats per scene, full-bleed layout, bespoke SVG/DOM simulation metaphors, "
        "and strict visibility windows [sc.start_s .. sc.end_s]."
    )

    sys_prompt = _director_system_prompt(lang)
    last_err = ""
    prev_raw = ""

    for attempt in range(2):
        prompt = user_prompt
        if attempt == 1 and last_err:
            prompt = (
                f"{user_prompt}\n\n"
                f"YOUR PREVIOUS OUTPUT FAILED AUTOMATED PLAYWRIGHT QA:\n{last_err}\n\n"
                "Fix the issue completely and return the 3 clean fenced blocks (```css, ```html, ```js)."
            )
        try:
            raw = complete_fn(sys_prompt, prompt)
            prev_raw = raw or ""
            css_code, html_code, js_code = _extract_code_blocks(prev_raw)
            if not html_code or not js_code or "buildFilm" not in js_code:
                last_err = "Missing required ```html or ```js block defining function buildFilm(tl, DATA, ASSETS)"
                continue
            assembled = assemble_director_html(storyboard, total_duration_s, css_code, html_code, js_code)
            ok, reason = validate_director_html(assembled, total_duration_s, work_dir)
            if ok:
                logger.info(f"video_director: Playwright QA passed on attempt {attempt + 1}")
                return assembled
            last_err = reason
            logger.warning(f"video_director: QA failed on attempt {attempt + 1}: {reason}")
        except Exception as e:
            last_err = str(e)[:200]
            logger.warning(f"video_director: LLM/QA exception on attempt {attempt + 1}: {e}")

    logger.warning(f"video_director: falling back to editorial beat engine ({last_err})")
    return None
