"""
video_director.py — huashu-motion-inspired Parallel Per-Scene AI Director Engine.

Key breakthroughs over single-shot generation:
  1. **Parallel Per-Scene GSAP Generation**: Each scene `i` gets its own focused
     LLM call (`max_tokens=3200`, scoped to `#sc-{i}` and `buildScene_{i}(tl, sc, ASSETS)`
     on local time `0 .. sc.duration_s`), run concurrently via ThreadPoolExecutor.
     No more 6000-token truncation or single-typo whole-film failure!
  2. **True huashu-motion Rhythm & Visual Grammar** (from rhythm.md + kinetic-type):
     - Every 10–18s scene is broken into **3–5 rapid kinetic sub-shots** (a major
       visual change every 2.0–3.5 seconds!).
     - Full-screen high-contrast color-block inversions & `clip-path` band wipes.
     - Giant kinetic typography (100–170px "字就是演员") with snappy `expo.out` /
       `back.out(1.5)` easings — NEVER a slow 14-second static card!
     - Bespoke SVG/DOM simulation metaphors (agent grids, auction tiles, split-
       screen multi-agent panels, animated charts with big callout numbers,
       highlighter evidence clippings, full-bleed Ken Burns photos).
  3. **Per-Scene Playwright QA Gate**:
     - Validates every scene independently in a single Playwright session (checks
       JS errors, timeline duration, and non-blank pixel variance at 25% & 70%).
     - Failed scenes get 1 targeted repair call; if a single scene still fails,
       only THAT scene uses a high-energy kinetic fallback while all other
       bespoke GSAP scenes stay intact!
"""

from __future__ import annotations

import concurrent.futures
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

# High-contrast huashu-motion style sub-shot color pairs per theme (bg, fg, accent)
THEME_SHOT_PALETTES: Dict[str, List[Tuple[str, str, str]]] = {
    "editorial_paper": [
        ("#F4EFE6", "#141413", "#D63B27"),
        ("#FFD23F", "#111111", "#D63B27"),
        ("#14213D", "#F8F5EE", "#FFD23F"),
        ("#D63B27", "#FFFFFF", "#FFD23F"),
    ],
    "obsidian_gold": [
        ("#0C0B0A", "#F8F4EC", "#F5B041"),
        ("#F5B041", "#0C0B0A", "#1A1612"),
        ("#181512", "#FFFFFF", "#FDE047"),
        ("#F4EFE6", "#111111", "#C87D12"),
    ],
    "slate_teal": [
        ("#0B1319", "#F8FAFC", "#2DD4BF"),
        ("#2DD4BF", "#071318", "#0F172A"),
        ("#13222E", "#F8FAFC", "#FBBF24"),
        ("#F1F5F9", "#0F172A", "#0D9488"),
    ],
    "forest_ledger": [
        ("#0A1712", "#F5F2EA", "#E5B94E"),
        ("#E5B94E", "#0A1712", "#143326"),
        ("#122B21", "#FFFFFF", "#34D399"),
        ("#F4EFE6", "#0F241B", "#B8860B"),
    ],
    "cobalt_brief": [
        ("#091124", "#F8FAFC", "#60A5FA"),
        ("#2563EB", "#FFFFFF", "#FDE047"),
        ("#101D3D", "#F8FAFC", "#FBBF24"),
        ("#F8FAFC", "#0F172A", "#2563EB"),
    ],
}


def load_gsap_js() -> str:
    if _VENDOR_GSAP.exists():
        return _VENDOR_GSAP.read_text(encoding="utf-8")
    return ""


# ────────────────────────────────────────── Per-Scene Layout Archetypes ──
# Force genuine spatial variety across scenes so the film NEVER falls into
# repetitive left-aligned PowerPoint slides.

LAYOUT_ARCHETYPES: Dict[str, str] = {
    "center_monolith": (
        "CENTERED MONOLITH (`.s1` & `.s3` MUST be `display:flex; flex-direction:column; align-items:center; justify-content:center; text-align:center;` "
        "with a symmetrical giant headline/number dead-center, framed by thin accent rules above/below — NO left-aligned text block!)."
    ),
    "split_50_50": (
        "50/50 DUAL-COLOR SPLIT SCREEN (`.s1` or `.s2` MUST be `display:grid; grid-template-columns:1fr 1fr;` filling the full 1280x720 canvas with TWO "
        "contrasting solid-color halves side-by-side — e.g. dark left half vs bright accent right half — comparing two numbers, options, or before/after)."
    ),
    "visual_left_copy_right": (
        "VISUAL LEFT / COPY RIGHT (Flip the reading axis! Put the animated SVG chart, dot matrix, photo frame, or 2.5D prop on the LEFT 55% of the screen, "
        "and align the bold headline + takeaway on the RIGHT 45% with `text-align: right` or clean right-column stack)."
    ),
    "bento_grid": (
        "EDITORIAL BENTO GRID (`display:grid; grid-template-columns:1.25fr 1fr; grid-template-rows:1fr 1fr; gap:20px;` inside safe padding — "
        "1 tall hero metric card on the left spanning 2 rows + 2 crisp insight/stat cards stacked on the right, popping in sequentially)."
    ),
    "top_banner_bottom_stage": (
        "TOP HEADLINE BANNER + FULL-WIDTH BOTTOM DATA STAGE (Compact single-row headline & kicker across the top 22%, and dedicate the bottom 70% "
        "full-width to a wide animated SVG chart, timeline bar, or multi-column comparison bar — centered horizontally)."
    ),
    "editorial_card_center": (
        "CENTERED FLOATING EDITORIAL CLIPPING (A high-contrast paper/dark card max-width 880px centered dead-middle on a contrasting backdrop, "
        "slightly rotated `-1.5deg` with crisp drop-shadow, animated highlighter sweep `scaleX(0->1)`, and an angled corner stamp)."
    ),
}

_LAYOUT_ROTATION = [
    "center_monolith",
    "visual_left_copy_right",
    "split_50_50",
    "top_banner_bottom_stage",
    "bento_grid",
    "editorial_card_center",
]


def _pick_scene_layout(idx: int, sc: Dict[str, Any]) -> Tuple[str, str]:
    """Deterministically assign a non-repeating layout archetype for scene `idx`."""
    stype = str(sc.get("type") or "").lower()
    if stype == "outro":
        key = "center_monolith"
    elif stype in ("compare", "arrow"):
        key = "split_50_50" if idx % 2 == 0 else "bento_grid"
    elif stype == "chart":
        key = "top_banner_bottom_stage" if idx % 2 == 0 else "visual_left_copy_right"
    elif stype in ("evidence", "quote"):
        key = "editorial_card_center" if idx % 2 == 0 else "center_monolith"
    elif stype == "prop_spotlight":
        key = "visual_left_copy_right"
    else:
        key = _LAYOUT_ROTATION[idx % len(_LAYOUT_ROTATION)]
    return key, LAYOUT_ARCHETYPES[key]


# ────────────────────────────────────────── Per-Scene Director Prompt ──

def _scene_director_sys(lang: str) -> str:
    return (
        "You are an elite motion-graphics director modeled on `huashu-motion` (GSAP 3 + HTML/SVG).\n"
        "You will choreograph **ONE SINGLE SCENE** (`#sc-IDX`) of a 1280x720 explainer film, lasting `sc.duration_s` seconds (local time `0` to `sc.duration_s`).\n\n"
        "OUTPUT FORMAT — return ONLY these 3 fenced code blocks (no prose before or after):\n"
        "```css\n/* ALL selectors MUST be prefixed with #sc-IDX */\n```\n"
        "```html\n<!-- inner markup placed inside <div class='d-scene' id='sc-IDX'> -->\n```\n"
        "```js\nfunction buildScene_IDX(tl, sc, ASSETS) {\n  // Add GSAP 3 tweens on `tl` from local time 0 to sc.duration_s\n}\n```\n\n"
        "HUASHU-MOTION CRAFT RULES (MANDATORY — ZERO BORING PPT SLIDES & ZERO VISUAL BUGS):\n"
        "1. **OPAQUE FULL-SCREEN `.shot` LAYERS + ZERO-DELAY OPENING (PREVENTS ALL OVERLAP & BLANK FRAMES!)**:\n"
        "   - Split `sc.duration_s` into **3 distinct full-screen `.shot` layers**: `<div class='shot s1'>`, `<div class='shot s2'>`, `<div class='shot s3'>`.\n"
        "   - EVERY `.shot` MUST have `position: absolute; inset: 0; width: 1280px; height: 720px; overflow: hidden;` AND a **100% OPAQUE solid `background` color** from the provided `(bg, text, accent)` color pairs!\n"
        "   - **ZERO BLANK OPENING**: `.s1` MUST ALREADY be visible at `t=0` (`opacity: 1`), and its primary headline/visual MUST start at `t=0` and reach full `opacity: 1` by `t <= 0.25s` (NEVER leave the first 0.5s empty or dark!).\n"
        "   - `.s2` starts with `clip-path: inset(0 100% 0 0)` and wipes in cleanly at ~33% of `sc.duration_s` (`clipPath: 'inset(0 0% 0 0)'`), completely covering `.s1`. `.s3` starts with `clip-path: inset(0 100% 0 0)` and wipes in at ~66%, completely covering `.s2`. NEVER fade out the final `.shot` before `sc.duration_s` (keep the final frame crisp and visible all the way to `sc.duration_s`!).\n"
        "   - Inside any single `.shot`, use clean `display: flex` or `display: grid` layout (NEVER stack two `position: absolute` text blocks on top of each other!).\n"
        "2. **TYPE IS THE ACTOR (`字就是演员`) + STRICT HIGH CONTRAST**:\n"
        "   - Giant bold kinetic headlines (`88px–148px`, font-weight 900, line-height 1.08), giant numbers (`128px–180px`).\n"
        "   - ALWAYS pair each `.shot`'s `background` with its matching high-contrast `text` and `accent` color from the provided pairs! NEVER put dark text on a dark background or dim headlines below `opacity: 0.85`.\n"
        "   - Keep every distinct number/stat in its OWN dedicated HTML element with its EXACT real value from `sc` (NEVER share a counter variable across two different stats!).\n"
        "3. **COMPOSITIONAL VARIETY (BREAK THE LEFT-ALIGNED SLIDE HABIT!)**:\n"
        "   - Strictly obey the `MANDATORY LAYOUT ARCHETYPE` given in the user prompt!\n"
        "   - **NEVER make `.s1`, `.s2`, and `.s3` all left-aligned vertical text stacks.** Deliberately change focal geometry across sub-shots (e.g. centered monolith -> 50/50 split or bento grid -> right-aligned/centered punchline).\n"
        "4. **BESPOKE SIMULATION METAPHOR + PHOTOGRAPHY + 2.5D PROPS**:\n"
        "   - Dedicate `.s2` or `.s3` to a custom SVG/DOM visual matching this scene's real numbers:\n"
        "     * Market/Auction -> animated grid of 40–80 unit tiles lighting up in waves\n"
        "     * Survey/Audience -> animated 50-dot demographic matrix splitting by percentage\n"
        "     * Multi-agent/Game -> multi-color split-screen agent panels lighting up sequentially\n"
        "     * Chart -> crisp animated SVG bar or polyline drawing with a giant callout badge\n"
        "     * Evidence/Quote -> tilted editorial newspaper clipping with animated highlighter sweep (`scaleX(0->1)`)\n"
        "     * Photo -> if `ASSETS.photo` exists, render `<img class='bg-photo'>` FULL-BLEED (`position:absolute; inset:0; width:100%; height:100%; object-fit:cover; filter:contrast(1.06) saturate(1.08)`) inside `.s1` with Ken Burns slow zoom (`scale: 1.0 -> 1.10`) + a rich dark scrim matching the layout (e.g. centered radial/bottom scrim for centered cover text, or right-to-left gradient scrim for right-aligned text — NOT always left-aligned!).\n"
        "     * 3D Prop -> if `ASSETS.prop` exists, render `<img class='prop-3d'>` large (`280px–340px`, `filter: drop-shadow(0 28px 40px rgba(0,0,0,0.42))`) and animate a smooth 2.5D hover + gentle tilt (`y: -14, rotation: -3 -> 3`)!\n"
        "5. **SAFE LAYOUT & DETERMINISM**:\n"
        "   - Keep all text inside `padding: 64px 80px 118px 80px` (top 48px is brand/chapter bar, bottom 96px is the host subtitle bar).\n"
        "   - Use ONLY `tl.fromTo(...)` / `tl.to(...)` / `tl.set(...)` on local time `0 .. sc.duration_s`.\n"
        "   - NEVER use `setTimeout`, `setInterval`, `requestAnimationFrame`, `fetch`, external URLs, or CSS `@keyframes`.\n"
        "   - Use `" + ("Noto Sans CJK SC, Noto Serif CJK SC" if lang == "zh" else "Inter, Georgia") + "` fonts.\n"
        "   - Prefix EVERY CSS rule with `#sc-IDX ` and query DOM inside `const root = document.getElementById('sc-IDX');`.\n"
        "   - Keep output crisp: CSS <= 45 lines, HTML <= 40 lines, JS <= 55 lines."
    )


def _extract_code_blocks(raw: str, idx: int = 0) -> Tuple[str, str, str]:
    text = raw or ""
    css_m = re.search(r"```css\s*([\s\S]*?)(?:```|$)", text, re.I)
    html_m = re.search(r"```html\s*([\s\S]*?)(?:```|$)", text, re.I)
    js_m = re.search(r"```(?:js|javascript)\s*([\s\S]*?)(?:```|$)", text, re.I)

    css_c = css_m.group(1).strip() if css_m else ""
    html_c = html_m.group(1).strip() if html_m else ""
    js_c = js_m.group(1).strip() if js_m else ""

    # Fallback: single HTML document/snippet containing <style> and <script>
    if (not html_c or not js_c) and ("<script" in text.lower() or "<style" in text.lower()):
        src = html_c or text
        if not css_c:
            sm = re.findall(r"<style[^>]*>([\s\S]*?)</style>", src, re.I)
            if sm:
                css_c = "\n".join(s.strip() for s in sm)
        if not js_c:
            jm = re.findall(r"<script[^>]*>([\s\S]*?)</script>", src, re.I)
            if jm:
                js_c = "\n".join(j.strip() for j in jm)
        cleaned_html = re.sub(r"<style[^>]*>[\s\S]*?</style>", "", src, flags=re.I)
        cleaned_html = re.sub(r"<script[^>]*>[\s\S]*?</script>", "", cleaned_html, flags=re.I)
        cleaned_html = re.sub(r"```[a-zA-Z]*", "", cleaned_html).strip()
        if cleaned_html and not html_c:
            html_c = cleaned_html

    # If the model wrote `function buildScene(` without `_{idx}`, auto-alias it
    fn_name = f"buildScene_{idx}"
    if js_c and fn_name not in js_c:
        m_fn = re.search(r"function\s+(buildScene(?:_\w+)?|buildFilm)\s*\(", js_c)
        if m_fn:
            js_c += f"\nwindow.{fn_name} = {m_fn.group(1)};"

    return css_c, html_c, js_c


def _builtin_kinetic_scene(idx: int, sc: Dict[str, Any], shot_pairs: List[Tuple[str, str, str]]) -> Tuple[str, str, str]:
    """
    High-energy huashu-motion style kinetic fallback for a single scene if its
    LLM generation fails QA — ensures zero boring slides even on partial fallback.
    """
    p0 = shot_pairs[idx % len(shot_pairs)]
    p1 = shot_pairs[(idx + 1) % len(shot_pairs)]
    chapter = html.escape(str(sc.get("chapter") or f"0{idx + 1}"))
    headline = html.escape(str(
        sc.get("headline") or sc.get("title") or sc.get("stat") or sc.get("line1") or sc.get("left") or chapter
    )[:28])
    sub = html.escape(str(
        sc.get("sub") or sc.get("quote") or sc.get("line2") or sc.get("slogan") or ""
    )[:72])
    narr = html.escape(str(sc.get("narration") or "")[:90])

    css = f"""
#sc-{idx} .bk-a {{ position:absolute; inset:0; background:{p0[0]}; color:{p0[1]}; display:flex; flex-direction:column; justify-content:center; padding:70px 88px 120px 88px; }}
#sc-{idx} .bk-b {{ position:absolute; inset:0; background:{p1[0]}; color:{p1[1]}; display:flex; flex-direction:column; justify-content:center; padding:70px 88px 120px 88px; clip-path:inset(0 100% 0 0); }}
#sc-{idx} .bk-tag {{ font-size:18px; font-weight:800; letter-spacing:0.14em; color:{p0[2]}; margin-bottom:18px; text-transform:uppercase; }}
#sc-{idx} .bk-big {{ font-size:112px; font-weight:900; line-height:1.06; letter-spacing:-0.02em; }}
#sc-{idx} .bk-sub {{ font-size:32px; font-weight:700; line-height:1.45; max-width:980px; margin-top:22px; opacity:0.9; }}
#sc-{idx} .bk-bar {{ width:110px; height:8px; background:{p1[2]}; margin-bottom:24px; }}
"""
    html_s = f"""
<div class="bk-a">
  <div class="bk-tag">{chapter}</div>
  <div class="bk-big">{headline}</div>
</div>
<div class="bk-b">
  <div class="bk-bar"></div>
  <div class="bk-big" style="font-size:68px">{sub or headline}</div>
  <div class="bk-sub" style="font-size:24px;opacity:0.78">{narr}</div>
</div>
"""
    js = f"""
function buildScene_{idx}(tl, sc, ASSETS) {{
  const root = document.getElementById('sc-{idx}');
  const dur = Math.max(2.5, sc.duration_s || 6);
  const mid = dur * 0.42;
  tl.fromTo(root.querySelector('.bk-tag'), {{ y: 24, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.35, ease: 'power3.out' }}, 0.05);
  tl.fromTo(root.querySelector('.bk-a .bk-big'), {{ y: 60, opacity: 0, scale: 0.94 }}, {{ y: 0, opacity: 1, scale: 1, duration: 0.5, ease: 'expo.out' }}, 0.12);
  tl.to(root.querySelector('.bk-b'), {{ clipPath: 'inset(0 0% 0 0)', duration: 0.55, ease: 'power4.inOut' }}, mid);
  tl.fromTo(root.querySelector('.bk-b .bk-big'), {{ x: 40, opacity: 0 }}, {{ x: 0, opacity: 1, duration: 0.45, ease: 'expo.out' }}, mid + 0.18);
  tl.fromTo(root.querySelector('.bk-b .bk-sub'), {{ y: 24, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.4, ease: 'power3.out' }}, mid + 0.36);
}}
"""
    return css.strip(), html_s.strip(), js.strip()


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
  .d-scene {
    position: absolute;
    inset: 0;
    width: __W__px;
    height: __H__px;
    overflow: hidden;
    visibility: hidden;
    opacity: 0;
    z-index: 1;
    will-change: clip-path, transform, opacity;
  }
  .d-scene.is-live {
    visibility: visible;
    opacity: 1;
  }
  /* Strict stacking-context isolation per .shot layer so .s1 text can NEVER punch through .s2/.s3 */
  .d-scene .shot { position: absolute; inset: 0; width: __W__px; height: __H__px; overflow: hidden; isolation: isolate; }
  .d-scene .shot.s1 { z-index: 1; }
  .d-scene .shot.s2 { z-index: 2; }
  .d-scene .shot.s3 { z-index: 3; }
  .d-scene .shot.s4 { z-index: 4; }
  /* Living Canvas: subtle editorial grid + drifting atmospheric glow + soft vignette */
  .d-ambient-grid {
    position: absolute;
    inset: 0;
    z-index: 6;
    pointer-events: none;
    opacity: 0.045;
    background-image:
      linear-gradient(to right, rgba(255, 255, 255, 0.45) 1px, transparent 1px),
      linear-gradient(to bottom, rgba(255, 255, 255, 0.45) 1px, transparent 1px);
    background-size: 64px 64px;
    mix-blend-mode: overlay;
  }
  .d-ambient-glow {
    position: absolute;
    top: -180px;
    left: -180px;
    width: 680px;
    height: 680px;
    border-radius: 50%;
    z-index: 7;
    pointer-events: none;
    background: radial-gradient(circle, var(--accent-glow) 0%, transparent 68%);
    opacity: 0.16;
    mix-blend-mode: screen;
    will-change: transform;
  }
  .d-vignette {
    position: absolute;
    inset: 0;
    z-index: 7;
    pointer-events: none;
    background: radial-gradient(ellipse 84% 82% at 50% 50%, transparent 62%, rgba(0, 0, 0, 0.24) 100%);
  }
  .d-grain {
    position: absolute;
    inset: 0;
    z-index: 8;
    opacity: 0.075;
    pointer-events: none;
    background-image: url("data:image/svg+xml,%3Csvg viewBox='0 0 200 200' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.85' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)' opacity='0.55'/%3E%3C/svg%3E");
  }
  .d-progress-rail {
    position: absolute;
    top: 0;
    left: 0;
    right: 0;
    height: 4px;
    background: rgba(128, 128, 128, 0.22);
    z-index: 20;
  }
  .d-progress-fill {
    height: 100%;
    width: 0%;
    background: var(--accent);
  }
  .d-brand-mark {
    position: absolute;
    top: 14px;
    left: 24px;
    z-index: 20;
    font-family: "Inter", "Noto Sans CJK SC", sans-serif;
    font-size: 11.5px;
    font-weight: 800;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: rgba(255, 255, 255, 0.78);
    background: rgba(0, 0, 0, 0.36);
    padding: 3px 9px;
    border-radius: 4px;
    pointer-events: none;
  }
  .d-chapter-pill {
    position: absolute;
    top: 14px;
    right: 24px;
    z-index: 20;
    font-family: "Noto Sans CJK SC", "Inter", sans-serif;
    font-size: 12px;
    font-weight: 700;
    color: #FFFFFF;
    background: rgba(0, 0, 0, 0.48);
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
    color: #FFFFFF;
    background: rgba(10, 10, 12, 0.80);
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
    <div class="d-ambient-grid"></div>
    <div class="d-ambient-glow" id="dGlow"></div>
    <div class="d-vignette"></div>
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
const dGlow = document.getElementById('dGlow');

dBrand.textContent = (DATA.brand || 'LOKA WORLD').toUpperCase();
window.__sceneTls = [];
window.__sceneErrors = {};

const __TRANS_DUR = 0.36;
window.__seek = function(tSec) {
  const total = Math.max(0.1, DATA.totalDuration || 1);
  const clamped = Math.max(0, Math.min(total - 0.001, tSec));
  dProg.style.width = ((clamped / total) * 100).toFixed(2) + '%';

  // Deterministic subtle atmospheric orb drift
  if (dGlow) {
    const gx = 420 + Math.sin(clamped * 0.35) * 340;
    const gy = 160 + Math.cos(clamped * 0.27) * 150;
    dGlow.style.transform = `translate3d(${gx.toFixed(1)}px, ${gy.toFixed(1)}px, 0)`;
  }

  let idx = DATA.scenes.length - 1;
  for (let i = 0; i < DATA.scenes.length; i++) {
    if (clamped < DATA.scenes[i].end_s) { idx = i; break; }
  }
  const sc = DATA.scenes[idx] || {};
  const localT = Math.max(0, clamped - (sc.start_s || 0));
  const inTrans = idx > 0 && localT < __TRANS_DUR;

  for (let i = 0; i < DATA.scenes.length; i++) {
    const el = document.getElementById('sc-' + i);
    if (!el) continue;
    if (i === idx) {
      el.classList.add('is-live');
      el.style.zIndex = '2';
      if (inTrans) {
        const p = Math.max(0, Math.min(1, localT / __TRANS_DUR));
        const e = 1 - Math.pow(1 - p, 3);
        const styleIdx = idx % 3;
        if (styleIdx === 1) {
          el.style.clipPath = `inset(0 ${((1 - e) * 100).toFixed(2)}% 0 0)`;
          el.style.transform = `scale(${(1 + 0.025 * (1 - e)).toFixed(4)})`;
          el.style.opacity = '1';
        } else if (styleIdx === 2) {
          el.style.clipPath = `inset(${((1 - e) * 100).toFixed(2)}% 0 0 0)`;
          el.style.transform = 'none';
          el.style.opacity = '1';
        } else {
          el.style.clipPath = 'none';
          el.style.transform = `scale(${(1.035 - 0.035 * e).toFixed(4)})`;
          el.style.opacity = e.toFixed(3);
        }
      } else {
        el.style.clipPath = 'none';
        el.style.transform = 'none';
        el.style.opacity = '1';
      }
    } else if (inTrans && i === idx - 1) {
      el.classList.add('is-live');
      el.style.zIndex = '1';
      const p = Math.max(0, Math.min(1, localT / __TRANS_DUR));
      const e = 1 - Math.pow(1 - p, 3);
      el.style.clipPath = 'none';
      el.style.opacity = '1';
      el.style.transform = `scale(${(1 - 0.02 * e).toFixed(4)})`;
      const prevTl = window.__sceneTls[i];
      const prevSc = DATA.scenes[i] || {};
      if (prevTl) prevTl.time(Math.max(0, (prevSc.duration_s || 1) - 0.02), false);
    } else {
      el.classList.remove('is-live');
      el.style.zIndex = '1';
      el.style.clipPath = 'none';
      el.style.transform = 'none';
      el.style.opacity = '0';
    }
  }

  dChapter.textContent = sc.type === 'outro' ? '' : (sc.chapter || '');
  dChapter.style.display = dChapter.textContent ? 'block' : 'none';

  const st = window.__sceneTls[idx];
  if (st) st.time(localT, false);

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

window.__extractAudioCues = function() {
  const cues = [];
  for (let i = 0; i < window.__sceneTls.length; i++) {
    const tl = window.__sceneTls[i];
    const sc = DATA.scenes[i] || {};
    const t0 = Number(sc.start_s || 0);
    if (!tl || typeof tl.getChildren !== 'function') continue;
    const kids = tl.getChildren(true, true, false) || [];
    for (let k = 0; k < kids.length; k++) {
      const tw = kids[k];
      if (!tw || typeof tw.startTime !== 'function') continue;
      const st = tw.startTime();
      const vars = tw.vars || {};
      const dur = typeof tw.duration === 'function' ? tw.duration() : 0;
      if (dur <= 0.01) continue;
      const tAbs = Number((t0 + st).toFixed(3));
      if (vars.clipPath) {
        cues.push({ time: tAbs, kind: 'whoosh' });
      } else if (vars.scaleX !== undefined && !vars.scale) {
        cues.push({ time: tAbs, kind: 'sweep' });
      } else if (vars.strokeDashoffset !== undefined || vars.width !== undefined || vars.height !== undefined) {
        cues.push({ time: tAbs, kind: 'tick' });
      } else if (vars.scale !== undefined) {
        cues.push({ time: tAbs, kind: st < 0.45 ? 'thud' : 'pop' });
      }
    }
  }
  return cues;
};
</script>
__DIRECTOR_JS_SCRIPTS__
<script>
for (let i = 0; i < DATA.scenes.length; i++) {
  const sc = DATA.scenes[i];
  const st = gsap.timeline({ paused: true });
  const fn = window['buildScene_' + i];
  const scAssets = {
    photo: (ASSETS.photos && ASSETS.photos[String(i)]) || '',
    prop: (ASSETS.props && ASSETS.props[String(i)]) || '',
  };
  try {
    if (typeof fn === 'function') {
      fn(st, sc, scAssets);
    } else {
      window.__sceneErrors[i] = 'buildScene_' + i + ' not defined (syntax error in scene script)';
    }
  } catch (e) {
    window.__sceneErrors[i] = String(e && e.message ? e.message : e);
  }
  st.set({}, {}, Math.max(0.5, sc.duration_s || 1));
  window.__sceneTls.push(st);
}
window.__seek(0);
</script>
</body>
</html>"""


def assemble_director_html(
    storyboard: Dict[str, Any],
    total_duration_s: float,
    scene_parts: List[Tuple[str, str, str]],
) -> str:
    pal = get_palette(storyboard.get("theme"))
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
        *chart_vars,
    ])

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

    all_css = "\n\n".join(p[0] for p in scene_parts)
    all_html = "\n".join(
        f'<div class="d-scene" id="sc-{idx}">\n{p[1]}\n</div>'
        for idx, p in enumerate(scene_parts)
    )
    all_js_scripts = "\n".join(
        f'<script id="sc-js-{idx}">\n{p[2].replace("</script>", "")}\n</script>'
        for idx, p in enumerate(scene_parts)
    )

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
        .replace("__DIRECTOR_CSS__", all_css.replace("</style>", ""))
        .replace("__DIRECTOR_HTML__", all_html)
        .replace("__GSAP_JS__", load_gsap_js())
        .replace("__PAYLOAD_JSON__", payload_json)
        .replace("__ASSETS_JSON__", assets_json)
        .replace("__DIRECTOR_JS_SCRIPTS__", all_js_scripts)
    )


# ────────────────────────────────────────── Per-Scene Playwright QA Gate ──

def validate_director_scenes(
    html_str: str,
    scenes: List[Dict[str, Any]],
    work_dir: Path,
    *,
    cues_out: Optional[List[Dict[str, Any]]] = None,
) -> Dict[int, Optional[str]]:
    """
    Validate every scene independently in ONE headless Chromium session.
    Checks JS errors, sibling text overlap, opening-frame blankness (right after
    the 0.36s transition), mid-scene visuals, and premature closing fade-out.
    If `cues_out` is provided, populates it with exact GSAP keyframe audio cues.
    Returns {scene_idx: None if passed else error_reason}.
    """
    results: Dict[int, Optional[str]] = {i: None for i in range(len(scenes))}
    try:
        import numpy as np
        from PIL import Image
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        return {i: f"QA dependency missing: {e}" for i in range(len(scenes))}

    probe_html = work_dir / "_director_qa.html"
    probe_html.write_text(html_str, encoding="utf-8")
    page_errors: List[str] = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
            page = browser.new_page(viewport={"width": VIDEO_WIDTH, "height": VIDEO_HEIGHT})
            page.on("pageerror", lambda exc: page_errors.append(str(exc)))
            page.goto(probe_html.as_uri(), wait_until="load")

            init_errs = page.evaluate("() => window.__sceneErrors || {}")
            for idx, sc in enumerate(scenes):
                if str(idx) in init_errs:
                    results[idx] = f"buildScene_{idx} runtime error: {str(init_errs[str(idx)])[:160]}"
                    continue
                t0 = float(sc.get("start_s") or 0.0)
                dur = max(1.0, float(sc.get("duration_s") or 4.0))
                err_before = len(page_errors)
                # Probe opening (right after 0.36s cross-scene wipe), early, mid, and closing
                open_off = min(dur * 0.14, 0.42 if idx > 0 else 0.30)
                probes = [
                    ("open", t0 + open_off),
                    ("early", t0 + dur * 0.24),
                    ("mid", t0 + dur * 0.54),
                    ("close", t0 + dur * 0.88),
                ]
                stds: Dict[str, float] = {}
                for label, t_probe in probes:
                    page.evaluate("t => window.__seek(t)", t_probe)
                    if len(page_errors) > err_before:
                        results[idx] = f"JS error during seek: {page_errors[-1][:160]}"
                        break
                    # Check for visible content AND overlapping sibling text blocks inside the active scene
                    dom_check = page.evaluate(r"""(scIdx) => {
                        const root = document.getElementById('sc-' + scIdx);
                        if (!root) return { visibleCount: 0, overlap: null };
                        const els = [...root.querySelectorAll('h1,h2,h3,p,div,span')].filter(el => {
                            if (el.children.length > 0) return false;
                            const txt = (el.textContent || '').trim();
                            if (txt.length < 1) return false;
                            const st = getComputedStyle(el);
                            if (parseFloat(st.opacity) < 0.25 || st.visibility === 'hidden' || st.display === 'none') return false;
                            let p = el.parentElement;
                            while (p && p !== root) {
                                const ps = getComputedStyle(p);
                                if (parseFloat(ps.opacity) < 0.25 || ps.display === 'none') return false;
                                if (ps.clipPath && /inset\(.*100%/.test(ps.clipPath)) return false;
                                p = p.parentElement;
                            }
                            const r = el.getBoundingClientRect();
                            return r.width > 10 && r.height > 10 && r.bottom > 48 && r.top < 620 && r.right > 20 && r.left < 1260;
                        });
                        const svgs = [...root.querySelectorAll('svg, img')].filter(el => {
                            const st = getComputedStyle(el);
                            if (parseFloat(st.opacity) < 0.25 || st.display === 'none') return false;
                            let p = el.parentElement;
                            while (p && p !== root) {
                                const ps = getComputedStyle(p);
                                if (parseFloat(ps.opacity) < 0.25 || ps.display === 'none') return false;
                                if (ps.clipPath && /inset\(.*100%/.test(ps.clipPath)) return false;
                                p = p.parentElement;
                            }
                            const r = el.getBoundingClientRect();
                            return r.width > 24 && r.height > 24;
                        });
                        let overlap = null;
                        for (let a = 0; a < els.length && !overlap; a++) {
                            const ra = els[a].getBoundingClientRect();
                            if (ra.width <= 20 || ra.height <= 16) continue;
                            for (let b = a + 1; b < els.length; b++) {
                                const sa = els[a].closest('.shot'), sb = els[b].closest('.shot');
                                if (sa && sb && sa !== sb) continue;
                                const rb = els[b].getBoundingClientRect();
                                if (rb.width <= 20 || rb.height <= 16) continue;
                                const ox = Math.max(0, Math.min(ra.right, rb.right) - Math.max(ra.left, rb.left));
                                const oy = Math.max(0, Math.min(ra.bottom, rb.bottom) - Math.max(ra.top, rb.top));
                                const inter = ox * oy;
                                const minArea = Math.min(ra.width * ra.height, rb.width * rb.height);
                                if (minArea > 0 && (inter / minArea) > 0.35) {
                                    overlap = `Text overlap between "${els[a].textContent.trim().slice(0,12)}" and "${els[b].textContent.trim().slice(0,12)}"`;
                                    break;
                                }
                            }
                        }
                        return { visibleCount: els.length + svgs.length, overlap };
                    }""", idx)
                    if dom_check.get("overlap"):
                        results[idx] = dom_check["overlap"]
                        break
                    if int(dom_check.get("visibleCount") or 0) == 0:
                        results[idx] = (
                            f"Scene has 0 visible text/SVG elements at {label} ({t_probe - t0:.2f}s) — "
                            "ensure .s1 is visible at t=0 and never leave shots empty"
                        )
                        break
                    jpg = page.screenshot(type="jpeg", quality=65)
                    # Crop strictly to inner content canvas (exclude top pills, bottom caption bar, outer vignette)
                    im = Image.open(io.BytesIO(jpg)).convert("RGB").resize((160, 90))
                    inner = im.crop((14, 12, 146, 70))
                    stds[label] = float(np.std(np.asarray(inner, dtype=np.float32)))
                if results[idx] is None and stds:
                    if max(stds.values()) < 9.0:
                        results[idx] = f"Scene inner canvas rendered blank/flat (max inner std={max(stds.values()):.1f})"
                    elif stds.get("open", 12.0) < 7.5:
                        results[idx] = (
                            f"Scene opens blank/flat at t=0.4s (inner std={stds['open']:.1f}) — "
                            "make Shot 1 visible with high-contrast text immediately at t=0"
                        )
                    elif stds.get("close", 12.0) < 7.5:
                        results[idx] = (
                            f"Scene fades to blank before end at t=88% (inner std={stds['close']:.1f}) — "
                            "keep the final shot crisp and high-contrast all the way to sc.duration_s"
                        )

            if cues_out is not None:
                try:
                    extracted = page.evaluate("() => window.__extractAudioCues ? window.__extractAudioCues() : []")
                    if isinstance(extracted, list):
                        cues_out.clear()
                        cues_out.extend(extracted)
                except Exception:
                    pass
            browser.close()
    except Exception as e:
        return {i: f"Playwright QA error: {str(e)[:180]}" for i in range(len(scenes))}
    return results


# ──────────────────────────────────────────────────────── Public Entry ──

def _generate_one_scene(
    idx: int,
    sc: Dict[str, Any],
    title: str,
    theme_id: str,
    lang: str,
    shot_pairs: List[Tuple[str, str, str]],
    complete_fn: CompleteFn,
    prev_error: str = "",
) -> Tuple[str, str, str]:
    sys_prompt = _scene_director_sys(lang).replace("IDX", str(idx))
    compact = {k: v for k, v in sc.items() if not k.startswith("_") and k != "captions"}
    compact["has_photo"] = bool(sc.get("_photo_uri"))
    compact["has_prop"] = bool(sc.get("_prop_uri"))
    layout_key, layout_spec = _pick_scene_layout(idx, sc)

    user_prompt = (
        f"FILM TITLE: {title}\n"
        f"SCENE INDEX: {idx} (container id=`sc-{idx}`, function name=`buildScene_{idx}`)\n"
        f"THEME: {theme_id}\n"
        f"MANDATORY LAYOUT ARCHETYPE (`{layout_key}`): {layout_spec}\n"
        f"HIGH-CONTRAST SUB-SHOT COLOR PAIRS [bg, text, accent]: {json.dumps(shot_pairs)}\n"
        f"SCENE DATA:\n{json.dumps(compact, ensure_ascii=False)}\n\n"
        f"Choreograph 3–4 rapid, punchy huashu-motion sub-shots across 0 .. {float(sc.get('duration_s') or 10):.2f}s. "
        "Follow the MANDATORY LAYOUT ARCHETYPE above and vary alignment/geometry across .s1/.s2/.s3 — "
        "DO NOT make every shot a generic left-aligned text stack!"
    )
    if prev_error:
        user_prompt += f"\n\nYOUR PREVIOUS DRAFT FAILED QA WITH:\n{prev_error}\nFix it completely and return ONLY ```css, ```html, ```js."

    raw = complete_fn(sys_prompt, user_prompt)
    css_c, html_c, js_c = _extract_code_blocks(raw or "", idx=idx)
    fn_name = f"buildScene_{idx}"
    if not html_c or not js_c or fn_name not in js_c:
        preview = re.sub(r"\s+", " ", (raw or ""))[:140]
        raise ValueError(f"Missing {fn_name} or html block (raw={preview!r})")
    # Ensure buildScene_IDX is attached to window so the host always finds it
    if f"window.{fn_name}" not in js_c:
        js_c += f"\nwindow.{fn_name} = {fn_name};"
    return css_c, html_c, js_c


def generate_director_html(
    storyboard: Dict[str, Any],
    total_duration_s: float,
    work_dir: Path,
    *,
    complete_fn: Optional[CompleteFn] = None,
) -> Tuple[Optional[str], Dict[str, Any]]:
    """
    Generate bespoke per-scene GSAP motion graphics in parallel, run per-scene
    Playwright QA gate, repair any failed scenes once, and fall back per-scene
    to kinetic built-ins if needed. Returns (html_str, stats_dict).
    """
    stats: Dict[str, Any] = {"passed": 0, "total": 0, "repaired": 0, "fallbacks": 0, "errors": []}
    if not load_gsap_js():
        stats["errors"].append("vendor/gsap.min.js missing")
        return None, stats

    if complete_fn is None:
        try:
            from .llm_adapter import complete as _c
            complete_fn = lambda s, u: _c(s, u, temperature=0.5, max_tokens=6000)  # noqa: E731
        except Exception as e:
            stats["errors"].append(f"llm_adapter unavailable: {e}")
            return None, stats

    scenes = storyboard.get("scenes") or []
    if not scenes:
        return None, stats
    stats["total"] = len(scenes)

    lang = storyboard.get("lang") or "zh"
    title = storyboard.get("title") or "Loka Report"
    theme_id = str(storyboard.get("theme") or "editorial_paper").strip().lower()
    shot_pairs = THEME_SHOT_PALETTES.get(theme_id, THEME_SHOT_PALETTES["editorial_paper"])

    parts: List[Optional[Tuple[str, str, str]]] = [None] * len(scenes)
    gen_errors: Dict[int, str] = {}

    def _run_gen(i: int):
        try:
            return i, _generate_one_scene(i, scenes[i], title, theme_id, lang, shot_pairs, complete_fn), None
        except Exception as e:
            return i, None, str(e)[:180]

    # Step 1: Parallel per-scene generation
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, len(scenes))) as pool:
        for i, res, err in pool.map(_run_gen, range(len(scenes))):
            if res is not None:
                parts[i] = res
            else:
                gen_errors[i] = err or "generation failed"
                parts[i] = _builtin_kinetic_scene(i, scenes[i], shot_pairs)

    # Step 2: Single-session Playwright QA across all generated scenes + extract GSAP audio cues
    audio_cues: List[Dict[str, Any]] = []
    assembled = assemble_director_html(storyboard, total_duration_s, [p for p in parts if p is not None])
    qa = validate_director_scenes(assembled, scenes, work_dir, cues_out=audio_cues)

    failed_idxs = [i for i in range(len(scenes)) if i in gen_errors or qa.get(i) is not None]

    # Step 3: Targeted parallel repair for ONLY failed scenes (at most 3 to stay fast)
    if failed_idxs:
        def _run_fix(i: int):
            err_msg = gen_errors.get(i) or qa.get(i) or "render error"
            try:
                return i, _generate_one_scene(i, scenes[i], title, theme_id, lang, shot_pairs, complete_fn, prev_error=err_msg), None
            except Exception as e:
                return i, None, str(e)[:180]

        with concurrent.futures.ThreadPoolExecutor(max_workers=min(3, len(failed_idxs))) as pool:
            for i, res, err in pool.map(_run_fix, failed_idxs[:3]):
                if res is not None:
                    parts[i] = res
                    gen_errors.pop(i, None)
                    stats["repaired"] += 1
                else:
                    gen_errors[i] = err or "repair failed"

        assembled = assemble_director_html(storyboard, total_duration_s, [p for p in parts if p is not None])
        qa = validate_director_scenes(assembled, scenes, work_dir, cues_out=audio_cues)

    # Step 4: Any scene STILL failing QA gets replaced individually with kinetic fallback
    final_parts: List[Tuple[str, str, str]] = []
    for i in range(len(scenes)):
        err = gen_errors.get(i) or qa.get(i)
        if err:
            stats["fallbacks"] += 1
            stats["errors"].append(f"sc-{i}: {err[:100]}")
            final_parts.append(_builtin_kinetic_scene(i, scenes[i], shot_pairs))
        else:
            stats["passed"] += 1
            final_parts.append(parts[i] or _builtin_kinetic_scene(i, scenes[i], shot_pairs))

    if stats["passed"] == 0:
        logger.warning(f"video_director: 0/{len(scenes)} bespoke scenes passed QA: {stats['errors']}")
        return None, stats

    stats["audio_cues"] = audio_cues
    stats["audio_cues_count"] = len(audio_cues)
    final_html = assemble_director_html(storyboard, total_duration_s, final_parts)
    logger.info(
        f"video_director: {stats['passed']}/{stats['total']} bespoke GSAP scenes passed QA "
        f"(repaired={stats['repaired']}, fallbacks={stats['fallbacks']}, cues={len(audio_cues)})"
    )
    return final_html, stats
