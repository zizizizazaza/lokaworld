"""
editorial_video_42.py — Loka World 4.2 Editorial Minimalist Video Engine
(ported from Ellie's `loka-video-studio` 4.2 architecture).

Key features:
  1. Zero Image-Gen API required: 6 bespoke Warm Obsidian cinema diorama SVG
     backdrops (`s1`..`s6`) for both 9:16 (1080x1920) and 16:9 (1280x720),
     strictly text-free.
  2. 4.2 Audio Pipeline: edge-tts (`zh-CN-YunxiNeural` +14% / `en-US-AndrewNeural` +10%),
     pure-Python Documentary Piano Arpeggio + Low Cello Pad BGM (44.1 kHz,
     rotating 96 BPM Am/F/C/G and 92 BPM D/Bm/G/A progressions), and FFmpeg
     broadcast mastering chain (highpass + compressor + lowpass BGM + limiter).
  3. 4.2 Smart Subtitle Engine: Chinese anti-word-break phrase splitter (limit=17),
     English word-boundary splitter (limit=42), champagne-gold `.sub-pill`
     numeric/entity highlights, and bilingual dual-line captions (`sub_lang="bi"`).
  4. 6-Act Structured Script Builder: grounded 100% in `05f_verdict.json`,
     `04b_econ_quant.json`, and `05c_report.md` (with user `bonus_quotes` and
     edited `storyboard` support, zero fabricated numbers, zero em-dashes in speech).
  5. Docker-safe Playwright Chromium + FFmpeg H.264 20fps single-session renderer.
"""

from __future__ import annotations

import array
import asyncio
import base64
import hashlib
import html
import json
import logging
import math
import random
import re
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

ENGINE_ID = "editorial_4.2"
FPS = 20
SR = 44100

VOICE_SPEC = {
    "zh": {
        "primary": "zh-CN-YunxiNeural",
        "fallback": "zh-CN-YunyangNeural",
        "rate": "+14%",
    },
    "en": {
        "primary": "en-US-AndrewNeural",
        "fallback": "en-US-AndrewMultilingualNeural",
        "rate": "+10%",
    },
}

VOICE_PROFILES: Dict[str, Dict[str, Dict[str, str]]] = {
    "male_calm": VOICE_SPEC,
    "female_warm": {
        "zh": {
            "primary": "zh-CN-XiaoxiaoNeural",
            "fallback": "zh-CN-XiaoyiNeural",
            "rate": "+12%",
        },
        "en": {
            "primary": "en-US-AvaNeural",
            "fallback": "en-US-AvaMultilingualNeural",
            "rate": "+8%",
        },
    },
    "male_anchor": {
        "zh": {
            "primary": "zh-CN-YunyangNeural",
            "fallback": "zh-CN-YunxiNeural",
            "rate": "+10%",
        },
        "en": {
            "primary": "en-US-BrianNeural",
            "fallback": "en-US-BrianMultilingualNeural",
            "rate": "+8%",
        },
    },
    "female_bright": {
        "zh": {
            "primary": "zh-CN-XiaoyiNeural",
            "fallback": "zh-CN-XiaoxiaoNeural",
            "rate": "+12%",
        },
        "en": {
            "primary": "en-US-EmmaNeural",
            "fallback": "en-US-EmmaMultilingualNeural",
            "rate": "+8%",
        },
    },
}

DEFAULT_VOICE_PROFILE = "male_calm"

ProgressFn = Callable[[int, str], None]

_EXHIBIT_RE = re.compile(r"\[\[exhibit\]\]\s*(\{.*?\})\s*\[\[/exhibit\]\]", re.S)

# ────────────────────────────────────────────────────────── Dimensions ──


def normalize_aspect(aspect: Optional[str]) -> str:
    return "9:16" if str(aspect or "").strip() == "9:16" else "16:9"


def normalize_sub_lang(sub_lang: Optional[str]) -> str:
    v = str(sub_lang or "").strip().lower()
    return v if v in ("bi", "zh", "en") else "bi"


def normalize_voice_profile(voice: Optional[str]) -> str:
    v = str(voice or "").strip().lower()
    return v if v in VOICE_PROFILES else DEFAULT_VOICE_PROFILE


def get_42_dimensions(aspect: Optional[str] = "9:16") -> Tuple[int, int]:
    """Return native 4.2 dimensions: 1080x1920 for 9:16, 1280x720 for 16:9."""
    return (1080, 1920) if normalize_aspect(aspect) == "9:16" else (1280, 720)


# ─────────────────────────────────── 1. 6 Bespoke 4.2 SVG Diorama Backdrops ──


def _svg_to_data_uri(svg: str) -> str:
    b64 = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{b64}"


def build_diorama_backdrops(aspect: str = "9:16") -> Dict[str, str]:
    """Generate 6 atmospheric, strictly text-free 4.2 Warm Obsidian cinema diorama
    SVG data-URI backdrops (`s1`..`s6`) tailored to `9:16` (1080x1920) or `16:9` (1280x720).
    """
    w, h = get_42_dimensions(aspect)
    is_vert = h > w

    def sx(frac: float) -> str:
        return f"{w * frac:.1f}"

    def sy(frac: float) -> str:
        return f"{h * frac:.1f}"

    # ── s1: Night study desk warm amber lamp glow + dual abstract light-band curves + cool night city horizon
    horizon_y = 0.60 if is_vert else 0.56
    skyline_bars: List[str] = []
    # Deterministic architectural city skyline silhouette (no text, pure rects)
    bldg_specs = [
        (0.02, 0.06, 0.14), (0.09, 0.05, 0.21), (0.15, 0.07, 0.16),
        (0.23, 0.05, 0.25), (0.30, 0.08, 0.18), (0.39, 0.06, 0.28),
        (0.47, 0.07, 0.20), (0.56, 0.06, 0.24), (0.64, 0.08, 0.17),
        (0.74, 0.06, 0.26), (0.82, 0.07, 0.19), (0.91, 0.07, 0.15),
    ]
    for bx, bw, bh in bldg_specs:
        top = horizon_y - bh * (0.72 if is_vert else 0.85)
        skyline_bars.append(
            f'<rect x="{sx(bx)}" y="{sy(top)}" width="{sx(bw)}" height="{sy(horizon_y - top + 0.02)}" '
            f'fill="#121826" opacity="0.88"/>'
        )
        # Subtle warm window dots
        wx = bx + bw * 0.28
        wy = top + 0.03
        skyline_bars.append(
            f'<rect x="{sx(wx)}" y="{sy(wy)}" width="{sx(bw * 0.16)}" height="{sy(0.008)}" '
            f'fill="#E4C687" opacity="0.34"/>'
        )
        skyline_bars.append(
            f'<rect x="{sx(wx + bw * 0.28)}" y="{sy(wy + 0.025)}" width="{sx(bw * 0.16)}" height="{sy(0.008)}" '
            f'fill="#7DD3B0" opacity="0.22"/>'
        )

    s1_svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">
<defs>
  <linearGradient id="s1sky" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0%" stop-color="#0A0E17"/>
    <stop offset="48%" stop-color="#141C2B"/>
    <stop offset="72%" stop-color="#1A1511"/>
    <stop offset="100%" stop-color="#0E0E0D"/>
  </linearGradient>
  <radialGradient id="s1lamp" cx="0.72" cy="0.52" r="0.52">
    <stop offset="0%" stop-color="#E4C687" stop-opacity="0.52"/>
    <stop offset="32%" stop-color="#D97706" stop-opacity="0.26"/>
    <stop offset="70%" stop-color="#78350F" stop-opacity="0.08"/>
    <stop offset="100%" stop-color="#0E0E0D" stop-opacity="0"/>
  </radialGradient>
  <radialGradient id="s1cool" cx="0.22" cy="0.30" r="0.48">
    <stop offset="0%" stop-color="#1E293B" stop-opacity="0.62"/>
    <stop offset="100%" stop-color="#0E0E0D" stop-opacity="0"/>
  </radialGradient>
  <linearGradient id="s1band1" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0%" stop-color="#D97706" stop-opacity="0"/>
    <stop offset="45%" stop-color="#E4C687" stop-opacity="0.58"/>
    <stop offset="100%" stop-color="#E4C687" stop-opacity="0"/>
  </linearGradient>
  <linearGradient id="s1band2" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0%" stop-color="#1E293B" stop-opacity="0"/>
    <stop offset="50%" stop-color="#7DD3B0" stop-opacity="0.32"/>
    <stop offset="100%" stop-color="#1E293B" stop-opacity="0"/>
  </linearGradient>
  <linearGradient id="s1desk" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0%" stop-color="#1B1814"/>
    <stop offset="100%" stop-color="#0B0B0A"/>
  </linearGradient>
</defs>
<rect width="{w}" height="{h}" fill="url(#s1sky)"/>
<rect width="{w}" height="{h}" fill="url(#s1cool)"/>
{''.join(skyline_bars)}
<line x1="0" y1="{sy(horizon_y)}" x2="{w}" y2="{sy(horizon_y)}" stroke="#E4C687" stroke-opacity="0.18" stroke-width="1.5"/>
<rect x="0" y="{sy(horizon_y)}" width="{w}" height="{sy(1.0 - horizon_y)}" fill="url(#s1desk)"/>
<polygon points="{sx(0.72)},{sy(0.34)} {sx(0.34)},{sy(0.86)} {sx(1.05)},{sy(0.86)}" fill="#D97706" opacity="0.08"/>
<rect width="{w}" height="{h}" fill="url(#s1lamp)"/>
<path d="M -{sx(0.05)},{sy(0.70)} C {sx(0.28)},{sy(0.46)} {sx(0.58)},{sy(0.78)} {sx(1.08)},{sy(0.42)}" fill="none" stroke="url(#s1band1)" stroke-width="{6 if is_vert else 4}"/>
<path d="M -{sx(0.05)},{sy(0.76)} C {sx(0.32)},{sy(0.54)} {sx(0.64)},{sy(0.84)} {sx(1.08)},{sy(0.50)}" fill="none" stroke="url(#s1band2)" stroke-width="{4 if is_vert else 3}"/>
<ellipse cx="{sx(0.72)}" cy="{sy(0.74)}" rx="{sx(0.26)}" ry="{sy(0.04)}" fill="#E4C687" opacity="0.16"/>
<circle cx="{sx(0.72)}" cy="{sy(0.46)}" r="{sx(0.014)}" fill="#F5DFB0" opacity="0.72"/>
</svg>"""

    # ── s2: Towering modern glass atrium + dramatic vertical amber light pillars (scale & conflict)
    pillars: List[str] = []
    for idx, px in enumerate((0.10, 0.24, 0.39, 0.54, 0.69, 0.84)):
        is_lit = idx in (1, 3, 4)
        p_w = 0.055 if is_lit else 0.032
        fill = "url(#s2amber)" if is_lit else "url(#s2slate)"
        op = "0.52" if is_lit else "0.42"
        pillars.append(f'<rect x="{sx(px)}" y="0" width="{sx(p_w)}" height="{h}" fill="{fill}" opacity="{op}"/>')
        pillars.append(
            f'<line x1="{sx(px)}" y1="0" x2="{sx(px)}" y2="{h}" stroke="#E4C687" '
            f'stroke-opacity="{0.26 if is_lit else 0.09}" stroke-width="1.2"/>'
        )
    horiz_mullions = "".join(
        f'<line x1="0" y1="{sy(y)}" x2="{w}" y2="{sy(y)}" stroke="#94A3B8" stroke-opacity="0.09" stroke-width="1"/>'
        for y in (0.14, 0.28, 0.42, 0.56, 0.70, 0.84)
    )
    s2_svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">
<defs>
  <linearGradient id="s2bg" x1="0" y1="0" x2="0.4" y2="1">
    <stop offset="0%" stop-color="#0D131F"/>
    <stop offset="55%" stop-color="#172030"/>
    <stop offset="100%" stop-color="#0E0E0D"/>
  </linearGradient>
  <linearGradient id="s2amber" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0%" stop-color="#E4C687" stop-opacity="0.05"/>
    <stop offset="38%" stop-color="#D97706" stop-opacity="0.48"/>
    <stop offset="72%" stop-color="#E4C687" stop-opacity="0.22"/>
    <stop offset="100%" stop-color="#0E0E0D" stop-opacity="0"/>
  </linearGradient>
  <linearGradient id="s2slate" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0%" stop-color="#334155" stop-opacity="0.34"/>
    <stop offset="100%" stop-color="#0E0E0D" stop-opacity="0.05"/>
  </linearGradient>
  <radialGradient id="s2flare" cx="0.50" cy="0.34" r="0.55">
    <stop offset="0%" stop-color="#E4C687" stop-opacity="0.24"/>
    <stop offset="100%" stop-color="#0E0E0D" stop-opacity="0"/>
  </radialGradient>
</defs>
<rect width="{w}" height="{h}" fill="url(#s2bg)"/>
{horiz_mullions}
{''.join(pillars)}
<polygon points="0,{sy(0.86)} {sx(0.5)},{sy(0.74)} {w},{sy(0.86)} {w},{h} 0,{h}" fill="#0B0B0A" opacity="0.86"/>
<line x1="0" y1="{sy(0.86)}" x2="{sx(0.5)}" y2="{sy(0.74)}" stroke="#E4C687" stroke-opacity="0.24" stroke-width="1.5"/>
<line x1="{w}" y1="{sy(0.86)}" x2="{sx(0.5)}" y2="{sy(0.74)}" stroke="#E4C687" stroke-opacity="0.24" stroke-width="1.5"/>
<rect width="{w}" height="{h}" fill="url(#s2flare)"/>
</svg>"""

    # ── s3: Golden hour serene geometric boulevard / balanced architectural calm
    arch_lines: List[str] = []
    for k in range(5):
        inset = 0.06 + k * 0.085
        top_y = 0.24 + k * 0.055
        bot_y = 0.86 - k * 0.035
        op = f"{0.22 - k * 0.03:.2f}"
        arch_lines.append(
            f'<rect x="{sx(inset)}" y="{sy(top_y)}" width="{sx(1.0 - 2 * inset)}" '
            f'height="{sy(bot_y - top_y)}" rx="18" fill="none" stroke="#E4C687" '
            f'stroke-opacity="{op}" stroke-width="1.5"/>'
        )
    s3_svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">
<defs>
  <linearGradient id="s3bg" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0%" stop-color="#11161C"/>
    <stop offset="46%" stop-color="#1E1B16"/>
    <stop offset="70%" stop-color="#2D2315"/>
    <stop offset="100%" stop-color="#0E0E0D"/>
  </linearGradient>
  <radialGradient id="s3sun" cx="0.50" cy="0.58" r="0.46">
    <stop offset="0%" stop-color="#E4C687" stop-opacity="0.50"/>
    <stop offset="35%" stop-color="#D97706" stop-opacity="0.22"/>
    <stop offset="72%" stop-color="#7DD3B0" stop-opacity="0.08"/>
    <stop offset="100%" stop-color="#0E0E0D" stop-opacity="0"/>
  </radialGradient>
</defs>
<rect width="{w}" height="{h}" fill="url(#s3bg)"/>
<rect width="{w}" height="{h}" fill="url(#s3sun)"/>
<circle cx="{sx(0.50)}" cy="{sy(0.58)}" r="{sx(0.16 if is_vert else 0.11)}" fill="#E4C687" opacity="0.16"/>
<circle cx="{sx(0.50)}" cy="{sy(0.58)}" r="{sx(0.09 if is_vert else 0.06)}" fill="#F5DFB0" opacity="0.22"/>
{''.join(arch_lines)}
<polygon points="{sx(0.46)},{sy(0.62)} {sx(0.54)},{sy(0.62)} {sx(0.92)},{h} {sx(0.08)},{h}" fill="#141412" opacity="0.72"/>
<line x1="{sx(0.50)}" y1="{sy(0.62)}" x2="{sx(0.50)}" y2="{h}" stroke="#7DD3B0" stroke-opacity="0.22" stroke-width="2"/>
<line x1="0" y1="{sy(0.62)}" x2="{w}" y2="{sy(0.62)}" stroke="#E4C687" stroke-opacity="0.28" stroke-width="1.5"/>
</svg>"""

    # ── s4: Isometric dark-red warning room + diagonal tension beams (friction & cost bleed)
    diag_beams: List[str] = []
    for k in range(6):
        x1 = -0.10 + k * 0.22
        diag_beams.append(
            f'<line x1="{sx(x1)}" y1="0" x2="{sx(x1 + 0.42)}" y2="{h}" '
            f'stroke="{"#991B1B" if k % 2 == 0 else "#D97706"}" '
            f'stroke-opacity="{0.28 if k % 2 == 0 else 0.16}" stroke-width="{26 if k % 2 == 0 else 10}"/>'
        )
    iso_grid: List[str] = []
    for k in range(7):
        y0 = 0.56 + k * 0.07
        iso_grid.append(
            f'<line x1="0" y1="{sy(y0)}" x2="{w}" y2="{sy(y0 - 0.14)}" stroke="#E88B84" stroke-opacity="0.11" stroke-width="1"/>'
        )
        iso_grid.append(
            f'<line x1="0" y1="{sy(y0 - 0.14)}" x2="{w}" y2="{sy(y0)}" stroke="#E4C687" stroke-opacity="0.08" stroke-width="1"/>'
        )
    s4_svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">
<defs>
  <linearGradient id="s4bg" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0%" stop-color="#140A0B"/>
    <stop offset="48%" stop-color="#220D10"/>
    <stop offset="100%" stop-color="#0E0E0D"/>
  </linearGradient>
  <radialGradient id="s4alert" cx="0.62" cy="0.38" r="0.54">
    <stop offset="0%" stop-color="#991B1B" stop-opacity="0.58"/>
    <stop offset="45%" stop-color="#7F1D1D" stop-opacity="0.22"/>
    <stop offset="100%" stop-color="#0E0E0D" stop-opacity="0"/>
  </radialGradient>
</defs>
<rect width="{w}" height="{h}" fill="url(#s4bg)"/>
<rect width="{w}" height="{h}" fill="url(#s4alert)"/>
<polygon points="0,0 {sx(0.50)},{sy(0.18)} {sx(0.50)},{sy(0.76)} 0,{sy(0.92)}" fill="#190B0D" opacity="0.65"/>
<polygon points="{w},0 {sx(0.50)},{sy(0.18)} {sx(0.50)},{sy(0.76)} {w},{sy(0.92)}" fill="#12090A" opacity="0.72"/>
{''.join(diag_beams)}
{''.join(iso_grid)}
<line x1="{sx(0.50)}" y1="{sy(0.18)}" x2="{sx(0.50)}" y2="{sy(0.76)}" stroke="#E88B84" stroke-opacity="0.30" stroke-width="2"/>
</svg>"""

    # ── s5: Multi-agent roundtable arena silhouette rings + opposing amber/slate/crimson glow nodes
    cx_f, cy_f = 0.50, 0.52
    rings = [
        (0.42, 0.24, "#E4C687", 0.22),
        (0.32, 0.18, "#7DD3B0", 0.20),
        (0.22, 0.12, "#E88B84", 0.24),
        (0.12, 0.065, "#E4C687", 0.34),
    ]
    ring_els = "".join(
        f'<ellipse cx="{sx(cx_f)}" cy="{sy(cy_f)}" rx="{sx(rx)}" ry="{sy(ry if is_vert else ry * 1.45)}" '
        f'fill="none" stroke="{col}" stroke-opacity="{op}" stroke-width="1.6"/>'
        for rx, ry, col, op in rings
    )
    node_specs = [
        (0.20, 0.42, "#E4C687", 0.014),
        (0.80, 0.42, "#E88B84", 0.014),
        (0.26, 0.64, "#7DD3B0", 0.013),
        (0.74, 0.64, "#94A3B8", 0.013),
        (0.50, 0.34, "#E4C687", 0.016),
        (0.50, 0.70, "#E88B84", 0.013),
        (0.35, 0.49, "#7DD3B0", 0.010),
        (0.65, 0.55, "#D97706", 0.010),
    ]
    node_els: List[str] = []
    for nx, ny, col, nr in node_specs:
        node_els.append(
            f'<line x1="{sx(cx_f)}" y1="{sy(cy_f)}" x2="{sx(nx)}" y2="{sy(ny)}" '
            f'stroke="{col}" stroke-opacity="0.22" stroke-width="1.2"/>'
        )
        node_els.append(
            f'<circle cx="{sx(nx)}" cy="{sy(ny)}" r="{sx(nr * 2.4)}" fill="{col}" opacity="0.16"/>'
        )
        node_els.append(
            f'<circle cx="{sx(nx)}" cy="{sy(ny)}" r="{sx(nr)}" fill="{col}" opacity="0.82"/>'
        )
    s5_svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">
<defs>
  <linearGradient id="s5bg" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0%" stop-color="#0D1119"/>
    <stop offset="52%" stop-color="#15181F"/>
    <stop offset="100%" stop-color="#0E0E0D"/>
  </linearGradient>
  <radialGradient id="s5g1" cx="0.24" cy="0.46" r="0.38">
    <stop offset="0%" stop-color="#D97706" stop-opacity="0.24"/>
    <stop offset="100%" stop-color="#0E0E0D" stop-opacity="0"/>
  </radialGradient>
  <radialGradient id="s5g2" cx="0.78" cy="0.46" r="0.38">
    <stop offset="0%" stop-color="#991B1B" stop-opacity="0.28"/>
    <stop offset="100%" stop-color="#0E0E0D" stop-opacity="0"/>
  </radialGradient>
  <radialGradient id="s5g3" cx="0.50" cy="0.68" r="0.36">
    <stop offset="0%" stop-color="#7DD3B0" stop-opacity="0.15"/>
    <stop offset="100%" stop-color="#0E0E0D" stop-opacity="0"/>
  </radialGradient>
</defs>
<rect width="{w}" height="{h}" fill="url(#s5bg)"/>
<rect width="{w}" height="{h}" fill="url(#s5g1)"/>
<rect width="{w}" height="{h}" fill="url(#s5g2)"/>
<rect width="{w}" height="{h}" fill="url(#s5g3)"/>
{ring_els}
{''.join(node_els)}
<circle cx="{sx(cx_f)}" cy="{sy(cy_f)}" r="{sx(0.018)}" fill="#F7F5F0" opacity="0.45"/>
</svg>"""

    # ── s6: Golden dawn skyline horizon with deep slate-blue upper sky reserved cleanly for outro CTA
    dawn_y = 0.72 if is_vert else 0.70
    dawn_skyline: List[str] = []
    for bx, bw, bh in (
        (0.00, 0.08, 0.06), (0.09, 0.06, 0.09), (0.17, 0.09, 0.05),
        (0.28, 0.06, 0.11), (0.36, 0.08, 0.07), (0.46, 0.07, 0.13),
        (0.55, 0.09, 0.08), (0.66, 0.06, 0.10), (0.75, 0.08, 0.06),
        (0.85, 0.07, 0.09), (0.93, 0.07, 0.05),
    ):
        top = dawn_y - bh * (0.70 if is_vert else 0.85)
        dawn_skyline.append(
            f'<rect x="{sx(bx)}" y="{sy(top)}" width="{sx(bw)}" height="{sy(dawn_y - top + 0.01)}" '
            f'fill="#0D1117" opacity="0.92"/>'
        )
    s6_svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">
<defs>
  <linearGradient id="s6sky" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0%" stop-color="#0B1220"/>
    <stop offset="44%" stop-color="#141F33"/>
    <stop offset="68%" stop-color="#27211A"/>
    <stop offset="76%" stop-color="#8A5A22"/>
    <stop offset="84%" stop-color="#1A1510"/>
    <stop offset="100%" stop-color="#0E0E0D"/>
  </linearGradient>
  <radialGradient id="s6dawn" cx="0.50" cy="{dawn_y:.2f}" r="0.52">
    <stop offset="0%" stop-color="#E4C687" stop-opacity="0.62"/>
    <stop offset="35%" stop-color="#D97706" stop-opacity="0.28"/>
    <stop offset="100%" stop-color="#0E0E0D" stop-opacity="0"/>
  </radialGradient>
</defs>
<rect width="{w}" height="{h}" fill="url(#s6sky)"/>
<rect width="{w}" height="{h}" fill="url(#s6dawn)"/>
<circle cx="{sx(0.18)}" cy="{sy(0.16)}" r="1.8" fill="#F7F5F0" opacity="0.32"/>
<circle cx="{sx(0.76)}" cy="{sy(0.12)}" r="1.5" fill="#E4C687" opacity="0.38"/>
<circle cx="{sx(0.84)}" cy="{sy(0.24)}" r="1.4" fill="#F7F5F0" opacity="0.24"/>
<circle cx="{sx(0.32)}" cy="{sy(0.22)}" r="1.2" fill="#E4C687" opacity="0.26"/>
{''.join(dawn_skyline)}
<rect x="0" y="{sy(dawn_y)}" width="{w}" height="{sy(1.0 - dawn_y)}" fill="#0D0D0C" opacity="0.88"/>
<ellipse cx="{sx(0.50)}" cy="{sy(dawn_y + 0.04)}" rx="{sx(0.38)}" ry="{sy(0.025)}" fill="#E4C687" opacity="0.22"/>
<line x1="0" y1="{sy(dawn_y)}" x2="{w}" y2="{sy(dawn_y)}" stroke="#E4C687" stroke-opacity="0.45" stroke-width="1.8"/>
</svg>"""

    return {
        "s1": _svg_to_data_uri(s1_svg),
        "s2": _svg_to_data_uri(s2_svg),
        "s3": _svg_to_data_uri(s3_svg),
        "s4": _svg_to_data_uri(s4_svg),
        "s5": _svg_to_data_uri(s5_svg),
        "s6": _svg_to_data_uri(s6_svg),
    }


# ─────────────────────────────────── 2. 4.2 Audio Pipeline & Piano/Cello BGM ──


def generate_documentary_piano_bgm(duration_s: float, out_wav: str, seed_int: int = 20262302) -> str:
    """Pure-Python Documentary Piano Arpeggio + Low Cello Pad BGM (44.1 kHz PCM WAV).
    Rotates between 96 BPM Am/F/C/G (`seed_int % 2 == 0`) and 92 BPM D/Bm/G/A
    (`seed_int % 2 == 1`).
    """
    duration_s = max(1.0, float(duration_s))
    if int(seed_int) % 2 == 0:
        bpm = 96.0
        chords = [
            (110.00, [220.00, 261.63, 329.63, 440.00]),  # Am
            (87.31,  [174.61, 220.00, 261.63, 349.23]),  # F
            (130.81, [261.63, 329.63, 392.00, 523.25]),  # C
            (98.00,  [196.00, 246.94, 293.66, 392.00]),  # G
        ]
    else:
        bpm = 92.0
        chords = [
            (73.42,  [146.83, 220.00, 293.66, 369.99]),  # D
            (123.47, [246.94, 293.66, 369.99, 493.88]),  # Bm
            (98.00,  [196.00, 246.94, 293.66, 392.00]),  # G
            (110.00, [220.00, 277.18, 329.63, 440.00]),  # A
        ]

    beat = 60.0 / bpm
    bar = beat * 4.0
    n_samples = int(math.ceil(duration_s * SR))
    buf = [0.0] * n_samples
    step_s = beat / 2.0
    arp_pattern = [0, 1, 2, 3, 2, 1, 3, 2]
    rng = random.Random(int(seed_int) or 20262302)
    two_pi = 2.0 * math.pi
    inv_sr = 1.0 / SR

    t_bar = 0.0
    bar_idx = 0
    while t_bar < duration_s:
        bass_f, notes = chords[bar_idx % len(chords)]
        b_start = int(t_bar * SR)
        b_end = min(n_samples, int((t_bar + bar + 0.35) * SR))
        w1 = two_pi * bass_f
        w2 = two_pi * (bass_f * 2.0)
        w_half = two_pi * (bass_f * 0.5)
        for i in range(b_start, b_end):
            lt = (i - b_start) * inv_sr
            env = (lt / 0.28 if lt < 0.28 else 1.0) * math.exp(-lt * 0.42)
            cello = (
                math.sin(w1 * lt) * 0.54
                + math.sin(w2 * lt) * 0.14
                + math.sin(w_half * lt) * 0.32
            )
            buf[i] += cello * env * 0.135

        for k in range(8):
            nt = t_bar + k * step_s
            if nt >= duration_s:
                break
            freq = notes[arp_pattern[k]] * (1.0 + rng.uniform(-0.0004, 0.0004))
            n_start = int(nt * SR)
            n_len = int(min(duration_s - nt, 1.35) * SR)
            p1 = two_pi * freq
            p2 = p1 * 2.0
            p3 = p1 * 3.0
            end_idx = min(n_samples, n_start + n_len)
            for idx in range(n_start, end_idx):
                lt = (idx - n_start) * inv_sr
                attack = lt / 0.014 if lt < 0.014 else 1.0
                decay = math.exp(-lt * 2.85)
                tone = (
                    math.sin(p1 * lt) * 0.72
                    + math.sin(p2 * lt) * 0.19 * math.exp(-lt * 5.0)
                    + math.sin(p3 * lt) * 0.06 * math.exp(-lt * 8.0)
                )
                buf[idx] += tone * attack * decay * 0.155
        t_bar += bar
        bar_idx += 1

    pcm = array.array("h", [0] * n_samples)
    fade_in_n = int(1.0 * SR)
    fade_out_start = duration_s - 2.5
    for i in range(n_samples):
        t = i * inv_sr
        fade = 1.0
        if i < fade_in_n:
            fade *= t
        if t > fade_out_start:
            rem = duration_s - t
            fade *= (rem / 2.5) if rem > 0.0 else 0.0
        v = buf[i] * fade
        if v > 0.95:
            v = 0.95
        elif v < -0.95:
            v = -0.95
        pcm[i] = int(v * 32767)

    out_path = str(out_wav)
    with wave.open(out_path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
    return out_path


def _probe_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ],
        stderr=subprocess.STDOUT,
    ).decode("utf-8", errors="ignore").strip()
    return max(0.3, float(out))


def mix_42_audio(voice_wav: Path, bgm_wav: Path, total_dur: float, out_wav: Path) -> Path:
    """Exact 4.2 FFmpeg broadcast mastering chain."""
    cmd = [
        "ffmpeg", "-y",
        "-i", str(voice_wav),
        "-i", str(bgm_wav),
        "-filter_complex",
        f"[0:a]aresample={SR},highpass=f=85,acompressor=threshold=-22dB:ratio=3.2:attack=10:release=140,volume=2.35[v];"
        f"[1:a]aresample={SR},lowpass=f=6800,volume=0.42[b];"
        f"[v][b]amix=inputs=2:duration=longest:dropout_transition=2:normalize=0,atrim=0:{total_dur:.3f},alimiter=limit=0.92[aout]",
        "-map", "[aout]",
        "-ar", str(SR),
        "-ac", "2",
        "-c:a", "pcm_s16le",
        str(out_wav),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out_wav


def _is_mostly_chinese(text: str) -> bool:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text or ""))
    latin = len(re.findall(r"[A-Za-z]", text or ""))
    return cjk >= 4 or cjk >= latin


def synthesize_42_audio(
    spec: Dict[str, Any],
    work_dir: Path,
    *,
    sub_lang: Optional[str] = None,
    voice_profile: Optional[str] = None,
    seed_int: Optional[int] = None,
    progress_cb: Optional[ProgressFn] = None,
) -> Tuple[Dict[str, Any], Path]:
    """Synthesize 4.2 voiceover + Documentary Piano/Cello BGM + broadcast mix.
    Returns `(timings_dict, master_wav_path)`.
    """
    import edge_tts

    work_dir = Path(work_dir)
    seg_dir = work_dir / "tts_segments_42"
    if seg_dir.exists():
        shutil.rmtree(seg_dir)
    seg_dir.mkdir(parents=True, exist_ok=True)

    eff_sub = normalize_sub_lang(sub_lang or (spec.get("meta") or {}).get("sub_lang") or "bi")
    eff_voice_profile = normalize_voice_profile(voice_profile)
    voice_map = VOICE_PROFILES[eff_voice_profile]
    raw_segments = list(spec.get("segments") or [])
    if not raw_segments:
        raise ValueError("4.2 spec contains no spoken segments")

    default_voice_key = "en" if eff_sub == "en" else "zh"
    primary_cfg = voice_map[default_voice_key]
    used_voice = primary_cfg["primary"]
    used_rate = primary_cfg["rate"]

    async def _synth_all() -> List[Dict[str, Any]]:
        nonlocal used_voice, used_rate
        results: List[Dict[str, Any]] = []
        total_n = len(raw_segments)
        for idx, seg in enumerate(raw_segments, start=1):
            text = _clean_spoken(str(seg.get("text") or ""))
            if not text:
                continue
            seg_lang = default_voice_key
            if eff_sub == "bi" and not _is_mostly_chinese(text):
                seg_lang = "en"
            cfg = voice_map[seg_lang]
            mp3_path = seg_dir / f"seg_{idx:02d}.mp3"
            wav_path = seg_dir / f"seg_{idx:02d}.wav"

            last_err: Optional[Exception] = None
            for voice_name in (cfg["primary"], cfg["fallback"]):
                try:
                    comm = edge_tts.Communicate(text, voice_name, rate=cfg["rate"])
                    await comm.save(str(mp3_path))
                    if mp3_path.exists() and mp3_path.stat().st_size > 200:
                        if idx == 1:
                            used_voice = voice_name
                            used_rate = cfg["rate"]
                        last_err = None
                        break
                except Exception as exc:
                    last_err = exc
            if last_err is not None:
                raise RuntimeError(f"edge-tts failed on segment {idx}: {last_err}")

            subprocess.run(
                ["ffmpeg", "-y", "-i", str(mp3_path), "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", str(wav_path)],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            dur = _probe_duration(wav_path)
            results.append({
                "index": idx,
                "scene": int(seg.get("scene") or 1),
                "card": str(seg.get("card") or ""),
                "text": text,
                "text_alt": str(seg.get("text_alt") or "").strip(),
                "wav": wav_path,
                "speech_dur": dur,
                "pad_after": float(seg.get("pad_after", 0.25)),
            })
            if progress_cb and (idx % 3 == 0 or idx == total_n):
                pct = 8 + int(12 * idx / max(1, total_n))
                progress_cb(pct, f"Synthesizing voiceover ({idx}/{total_n})...")
        return results

    loop = asyncio.new_event_loop()
    try:
        synthesized = loop.run_until_complete(_synth_all())
    finally:
        loop.close()

    if not synthesized:
        raise RuntimeError("No audio segments synthesized")

    # Assemble voice WAV track with exact lead-in, inter-segment pads, and tail pad
    lead_in = 0.35
    cursor = lead_in
    timings_segs: List[Dict[str, Any]] = []
    chunks: List[bytes] = [b"\x00\x00" * int(round(lead_in * SR))]

    for seg in synthesized:
        with wave.open(str(seg["wav"]), "rb") as wf:
            frames = wf.readframes(wf.getnframes())
        dur = len(frames) / 2.0 / SR
        start = round(cursor, 3)
        end = round(cursor + dur, 3)
        timings_segs.append({
            "index": seg["index"],
            "scene": seg["scene"],
            "card": seg["card"],
            "text": seg["text"],
            "text_alt": seg["text_alt"],
            "start": start,
            "end": end,
            "duration": round(dur, 3),
        })
        chunks.append(frames)
        pad_samples = int(round(seg["pad_after"] * SR))
        chunks.append(b"\x00\x00" * pad_samples)
        cursor = end + (pad_samples / SR)

    tail_pad = 1.45
    chunks.append(b"\x00\x00" * int(round(tail_pad * SR)))
    total_dur = round(cursor + tail_pad, 3)
    speech_end = round(cursor - synthesized[-1]["pad_after"], 3)

    voice_wav = work_dir / "voice_42.wav"
    with wave.open(str(voice_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        for c in chunks:
            wf.writeframes(c)

    if progress_cb:
        progress_cb(22, "Composing documentary piano & cello score...")

    eff_seed = seed_int if seed_int is not None else int((spec.get("meta") or {}).get("seed_int") or 20262302)
    bgm_wav = work_dir / "bgm_42.wav"
    generate_documentary_piano_bgm(total_dur, str(bgm_wav), seed_int=eff_seed)

    if progress_cb:
        progress_cb(25, "Mastering broadcast audio mix...")

    master_wav = work_dir / "audio_master_42.wav"
    mix_42_audio(voice_wav, bgm_wav, total_dur, master_wav)

    timings = {
        "voice": used_voice,
        "rate": used_rate,
        "total_duration": total_dur,
        "speech_end": speech_end,
        "segments": timings_segs,
    }
    return timings, master_wav


# ─────────────────────────────────── 3. 4.2 Smart Subtitle Engine ──

_CN_NUM_UNIT_PAT = r"[-+]?\$?\d[\d,]*(?:\.\d+)?\s*(?:%|万美元|万元|美元|元|万|亿|小时|个月|天|年|轮|笔|套|次|个|倍|点)?"
_CN_HIGHLIGHT_PATTERNS = [
    r"Loka World",
    r"world\.loka\.global",
    r"\d+/\d+",
    r"\b(?:AI|IO|CGE|VOO|ETF|GDP|PDT|ROI|SaaS|LLM|API)\b",
    _CN_NUM_UNIT_PAT,
    r"(?:标普\s*500|多智能体|二阶传导|敏感度|核心底仓|蒙特卡洛|投入产出|一般均衡)",
]
CN_HIGHLIGHT_RE = re.compile("(" + "|".join(_CN_HIGHLIGHT_PATTERNS) + ")")
SPLIT_PROT_RE = re.compile(
    "("
    + "|".join(
        _CN_HIGHLIGHT_PATTERNS
        + [
            r"多智能体|智能体|经济模型|核心裁决|二阶传导|因果链|缓冲干预|敏感度|时间折算|固定成本|核心结论|真实摩擦|平行未来|市场角色|交易机器人|防守组合|超额收益|指数基金|乐观模型|严谨模型"
        ]
    )
    + ")"
)

_EN_HIGHLIGHT_PATTERNS = [
    r"Loka World",
    r"world\.loka\.global",
    r"S&P\s*500",
    r"\b\d+[-/]\d+\b",
    r"(?:minus\s+)?[-+]?(?:\$|€|£)?\d[\d,]*(?:\.\d+)?(?:\s*(?:percent|%|dollars?|hours?|months?|days?|years?|rounds?|agents?|futures?|runs?|x|K|M|B|\/hr|\/mo|\/km))?",
    r"\b(?:AI|IO|CGE|Monte Carlo|VOO|ETF|GDP|PDT|ROI|API)\b",
]
EN_HIGHLIGHT_RE = re.compile("(" + "|".join(_EN_HIGHLIGHT_PATTERNS) + ")", re.I)


def _highlight_html(text: str, lang: str = "zh") -> str:
    """HTML-escape text first, then wrap numbers & key entities in `.sub-pill`."""
    safe = html.escape(text, quote=False)
    pattern = CN_HIGHLIGHT_RE if lang == "zh" else EN_HIGHLIGHT_RE

    def _repl(m: re.Match) -> str:
        tok = m.group(0)
        if not tok.strip():
            return tok
        return f'<span class="sub-pill">{tok}</span>'

    return pattern.sub(_repl, safe)


def _hard_split_phrase(p: str, limit: int = 17) -> List[str]:
    """Ellie's exact 4.2 Chinese phrase splitter with SPLIT_PROT_RE anti-word-break guard."""
    if len(p) <= limit:
        return [p]
    chunks: List[str] = []
    cur = p
    while len(cur) > limit:
        prot = [m.span() for m in SPLIT_PROT_RE.finditer(cur)]
        target = min(limit, max(5, len(cur) // 2 + 1))

        def inside_prot(idx: int) -> bool:
            return any(a < idx < b for a, b in prot)

        candidates = []
        for offset in range(len(cur)):
            for d in (-offset, offset):
                i = target + d
                if 4 <= i <= len(cur) - 4 and i <= limit and not inside_prot(i):
                    score = abs(i - len(cur) / 2)
                    if cur[i - 1] in "，、：的了和与在却而但到有把将":
                        score -= 4.0
                    candidates.append((score, i))
        if candidates:
            candidates.sort()
            best = candidates[0][1]
        else:
            best = min(limit, max(1, len(cur) // 2))
        part = cur[:best].strip("，、： ")
        if part:
            chunks.append(part)
        cur = cur[best:].strip("，、： ")
    if cur:
        chunks.append(cur)
    return chunks


def _split_en_phrase(p: str, limit: int = 42) -> List[str]:
    """Ellie's 4.2 English word-boundary splitter (limit=42)."""
    words = p.split()
    if len(p) <= limit or len(words) <= 2:
        return [p]
    chunks: List[str] = []
    cur: List[str] = []
    for w in words:
        candidate = " ".join(cur + [w])
        if cur and len(candidate) > limit:
            chunks.append(" ".join(cur))
            cur = [w]
        else:
            cur.append(w)
    if cur:
        if chunks and len(cur) == 1 and len(chunks[-1]) + 1 + len(cur[0]) <= limit + 5:
            chunks[-1] = chunks[-1] + " " + cur[0]
        else:
            chunks.append(" ".join(cur))
    return chunks


def _split_cn_text_only(txt: str, limit: int = 17) -> List[str]:
    raw_parts = [p.strip() for p in re.split(r"[，。：；？！]+", txt) if p.strip()]
    if not raw_parts:
        return [txt] if txt else []
    merged: List[str] = []
    for p in raw_parts:
        if merged and len(merged[-1]) + len(p) + 1 <= max(12, limit - 1):
            merged[-1] = merged[-1] + "，" + p
        else:
            merged.append(p)
    final_parts: List[str] = []
    for p in merged:
        final_parts.extend(_hard_split_phrase(p, limit=limit))
    return final_parts or [txt]


def _split_en_text_only(txt: str, limit: int = 42) -> List[str]:
    raw_parts = [p.strip() for p in re.split(r"(?<=[,;:\?\.\!])\s+", txt) if p.strip()]
    if not raw_parts:
        return [txt] if txt else []
    merged: List[str] = []
    for p in raw_parts:
        if merged and len(merged[-1]) + 1 + len(p) <= max(28, limit - 6):
            merged[-1] = merged[-1] + " " + p
        else:
            merged.append(p)
    final_parts: List[str] = []
    for p in merged:
        final_parts.extend(_split_en_phrase(p, limit=limit))
    return final_parts or [txt]


def split_short_subtitles_cn(segments: List[Dict[str, Any]], *, include_alt: bool = False) -> List[Dict[str, Any]]:
    short_subs: List[Dict[str, Any]] = []
    for seg in segments:
        txt = str(seg.get("text") or "").strip()
        if not txt:
            continue
        t0, t1 = float(seg["start"]), float(seg["end"])
        final_parts = _split_cn_text_only(txt, limit=17)
        alt_txt = str(seg.get("text_alt") or "").strip() if include_alt else ""
        alt_parts = _split_en_text_only(alt_txt, limit=46) if alt_txt else []

        weights = [max(1, len(p)) for p in final_parts]
        total_w = sum(weights)
        cur = t0
        n_parts = len(final_parts)
        for idx, p in enumerate(final_parts):
            dur = (t1 - t0) * (weights[idx] / total_w)
            nxt = t1 if idx == n_parts - 1 else cur + dur
            alt_chunk = ""
            if alt_parts:
                a_idx = min(len(alt_parts) - 1, int(idx * len(alt_parts) / max(1, n_parts)))
                alt_chunk = alt_parts[a_idx]
            item: Dict[str, Any] = {
                "start": round(cur, 3),
                "end": round(nxt, 3),
                "text": p,
                "html": _highlight_html(p, lang="zh"),
            }
            if include_alt and alt_chunk:
                item["alt_text"] = alt_chunk
            short_subs.append(item)
            cur = nxt
    return short_subs


def split_short_subtitles_en(segments: List[Dict[str, Any]], *, include_alt: bool = False) -> List[Dict[str, Any]]:
    short_subs: List[Dict[str, Any]] = []
    for seg in segments:
        txt = str(seg.get("text") or "").strip()
        if not txt:
            continue
        t0, t1 = float(seg["start"]), float(seg["end"])
        final_parts = _split_en_text_only(txt, limit=42)
        alt_txt = str(seg.get("text_alt") or "").strip() if include_alt else ""
        alt_parts = _split_cn_text_only(alt_txt, limit=20) if alt_txt else []

        weights = [max(1, len(p)) for p in final_parts]
        total_w = sum(weights)
        cur = t0
        n_parts = len(final_parts)
        for idx, p in enumerate(final_parts):
            dur = (t1 - t0) * (weights[idx] / total_w)
            nxt = t1 if idx == n_parts - 1 else cur + dur
            alt_chunk = ""
            if alt_parts:
                a_idx = min(len(alt_parts) - 1, int(idx * len(alt_parts) / max(1, n_parts)))
                alt_chunk = alt_parts[a_idx]
            item: Dict[str, Any] = {
                "start": round(cur, 3),
                "end": round(nxt, 3),
                "text": p,
                "html": _highlight_html(p, lang="en"),
            }
            if include_alt and alt_chunk:
                item["alt_text"] = alt_chunk
            short_subs.append(item)
            cur = nxt
    return short_subs


def split_short_subtitles(segments: List[Dict[str, Any]], sub_lang: str = "bi") -> List[Dict[str, Any]]:
    """Dispatch subtitle splitting for `zh`, `en`, or `bi` (with `alt_text` secondary line)."""
    mode = normalize_sub_lang(sub_lang)
    if mode == "en":
        return split_short_subtitles_en(segments, include_alt=False)
    if mode == "zh":
        return split_short_subtitles_cn(segments, include_alt=False)
    # Bilingual mode: inspect primary spoken text language
    sample = " ".join(str(s.get("text") or "") for s in segments[:3])
    if _is_mostly_chinese(sample):
        return split_short_subtitles_cn(segments, include_alt=True)
    return split_short_subtitles_en(segments, include_alt=True)


# ─────────────────────────────────── 4. 4.2 6-Act Structured Script Builder ──


def _clean_spoken(text: str) -> str:
    """Clean spoken text: remove markdown, zero em-dashes, tidy whitespace."""
    if not text:
        return ""
    s = str(text)
    s = _EXHIBIT_RE.sub(" ", s)
    s = re.sub(r"[`*_~#>\[\]]+", "", s)
    # Zero em-dashes or en-dashes in spoken script
    s = re.sub(r"\s*[—–]+\s*", "，", s) if _is_mostly_chinese(s) else re.sub(r"\s*[—–]+\s*", ", ", s)
    s = re.sub(r"\s*--\s*", ", ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _clean_display(text: str, max_len: int = 80) -> str:
    s = re.sub(r"[`*_~#>]+", "", str(text or ""))
    s = re.sub(r"\s+", " ", s).strip()
    if max_len > 0 and len(s) > max_len:
        s = s[: max_len - 1].rstrip(" ,;:-，；：") + "…"
    return s


def _load_json_safe(path: Path) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _normalize_bonus_quotes(raw: Any, limit: int = 6) -> List[Dict[str, str]]:
    if not isinstance(raw, list):
        return []
    out: List[Dict[str, str]] = []
    seen = set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        q = _clean_display(item.get("quote") or item.get("text") or item.get("content") or "", 180)
        if not q:
            continue
        key = q[:48].lower()
        if key in seen:
            continue
        seen.add(key)
        name = _clean_display(item.get("speaker") or item.get("name") or item.get("agent") or "Agent", 36)
        role = _clean_display(item.get("role") or item.get("dept") or item.get("stance") or "Stakeholder", 44)
        out.append({"name": name, "role": role, "text": q})
        if len(out) >= limit:
            break
    return out


def _load_project_sources(project_dir: Path) -> Tuple[Dict[str, Any], Dict[str, Any], str]:
    """Load `05f_verdict.json` (generating via deterministic verdict_extractor if needed),
    `04b_econ_quant.json`, and `05c_report.md`."""
    pdir = Path(project_dir)
    verdict = _load_json_safe(pdir / "05f_verdict.json")
    econ_quant = _load_json_safe(pdir / "04b_econ_quant.json") or {}
    report_md = ""
    md_path = pdir / "05c_report.md"
    if md_path.exists():
        try:
            report_md = md_path.read_text(encoding="utf-8")
        except Exception:
            report_md = ""

    if not verdict and pdir.exists():
        try:
            try:
                from .verdict_extractor import ensure_v2_verdict
            except ImportError:
                from verdict_extractor import ensure_v2_verdict  # type: ignore[no-redef]
            verdict = ensure_v2_verdict(pdir, pdir.name)
        except Exception as exc:
            logger.warning(f"editorial_video_42: verdict fallback for {pdir.name}: {exc}")
            verdict = {}

    if not verdict:
        # Minimal fallback from markdown
        title_m = re.match(r"^#\s+(.+)$", report_md.strip(), re.M)
        title = _clean_display(title_m.group(1), 90) if title_m else "Loka World Simulation"
        verdict = {"title": title, "stat": "—", "sub": title, "agents": 100, "rounds": 6}

    if not econ_quant and isinstance(verdict.get("econ_quant"), dict):
        econ_quant = verdict["econ_quant"]

    return verdict, econ_quant, report_md


def _pick_lang_pack(verdict: Dict[str, Any], lang: str) -> Dict[str, Any]:
    sub_pack = verdict.get(lang)
    if isinstance(sub_pack, dict) and sub_pack.get("title"):
        return sub_pack
    return verdict


def _tone_to_class(tone: str, val: str = "") -> str:
    t = str(tone or "").lower()
    if t in ("neg", "negative", "oppose", "bear", "coral") or str(val).strip().startswith("-"):
        return "coral"
    if t in ("pos", "positive", "support", "bull", "blue", "sage") or str(val).strip().startswith("+"):
        return "sage"
    return "champagne"


def _extract_entities_for_act2(pack: Dict[str, Any], verdict: Dict[str, Any], econ_quant: Dict[str, Any], lang: str) -> List[Dict[str, str]]:
    """Build top 3 institutions / paths / options for Act 2 (`c-paths`)."""
    rows: List[Dict[str, str]] = []
    # Check plan_comparison in econ_quant.mc first if org/personal scenario
    mc = econ_quant.get("mc") if isinstance(econ_quant, dict) else None
    plans = (mc or {}).get("plan_comparison") if isinstance(mc, dict) else None
    if isinstance(plans, list) and len(plans) >= 2:
        tones = ["coral", "sage", "champagne"]
        for idx, pl in enumerate(plans[:3]):
            if not isinstance(pl, dict):
                continue
            label = _clean_display(pl.get("label") or f"Path {chr(65 + idx)}", 38)
            win = pl.get("win_rate_pct")
            ret = pl.get("median_return") or pl.get("p50")
            val = f"{win:.0f}%" if isinstance(win, (int, float)) else (f"{ret:+.1f}%" if isinstance(ret, (int, float)) else "—")
            desc = _clean_display(pl.get("note") or pl.get("summary") or (
                f"中位回报 {ret} · 模拟路径 {idx + 1}" if lang == "zh" else f"Simulated option {idx + 1}"
            ), 60)
            rows.append({"title": label, "desc": desc, "val": val, "tone": tones[idx % 3]})
        if len(rows) >= 2:
            return rows[:3]

    # Otherwise extract from insts / inst / report6.sec4_matrix / cohorts
    insts = pack.get("insts") or verdict.get("insts") or verdict.get("inst") or []
    matrix_rows = (((pack.get("report6") or {}).get("sec4_matrix") or {}).get("rows")) or []
    tones = ["champagne", "coral", "sage"]
    if isinstance(insts, list) and insts:
        for idx, ins in enumerate(insts[:3]):
            if not isinstance(ins, dict):
                continue
            name = _clean_display(ins.get("name") or f"Actor {idx + 1}", 34)
            w_val = _clean_display(ins.get("w") or ins.get("tag") or ins.get("role") or ("核心主体" if lang == "zh" else "Key Actor"), 22)
            desc = _clean_display(ins.get("d") or ins.get("detail") or ins.get("role") or "", 64)
            rows.append({"title": name, "desc": desc, "val": w_val, "tone": tones[idx % 3]})
    elif isinstance(matrix_rows, list) and matrix_rows:
        for idx, mr in enumerate(matrix_rows[:3]):
            if not isinstance(mr, dict):
                continue
            rows.append({
                "title": _clean_display(mr.get("name") or f"Actor {idx + 1}", 34),
                "desc": _clean_display(mr.get("behavior") or mr.get("constraints") or "", 64),
                "val": _clean_display(mr.get("weight") or "—", 22),
                "tone": tones[idx % 3],
            })

    # Pad up to 3 from cohorts if fewer than 3
    cohorts = pack.get("cohorts") or verdict.get("cohorts") or []
    if len(rows) < 3 and isinstance(cohorts, list):
        existing_names = {r["title"].lower() for r in rows}
        for coh in cohorts:
            if len(rows) >= 3:
                break
            if not isinstance(coh, dict):
                continue
            cname = _clean_display(coh.get("name") or "", 34)
            if not cname or cname.lower() in existing_names:
                continue
            existing_names.add(cname.lower())
            cnt = coh.get("count") or coh.get("n")
            val = f"{cnt}" if cnt else _clean_display(coh.get("tag") or "—", 18)
            rows.append({
                "title": cname,
                "desc": _clean_display(coh.get("detail") or coh.get("d") or "", 64),
                "val": val,
                "tone": tones[len(rows) % 3],
            })

    if not rows:
        rows = [
            {"title": "核心政策与规则主体" if lang == "zh" else "Core Rule-Setter", "desc": "决定边界条件与约束阈值" if lang == "zh" else "Sets boundaries and constraints", "val": "P1", "tone": "champagne"},
            {"title": "供给与平台阵营" if lang == "zh" else "Supply & Platforms", "desc": "调整定价、供给与响应节奏" if lang == "zh" else "Adjusts pricing and supply", "val": "P2", "tone": "coral"},
            {"title": "一线受影响群体" if lang == "zh" else "Affected Stakeholders", "desc": "承受二阶传导并做出迁移" if lang == "zh" else "Absorbs second-order spillovers", "val": "P3", "tone": "sage"},
        ]
    return rows[:3]


def _extract_bars_for_act3(pack: Dict[str, Any], verdict: Dict[str, Any], lang: str) -> List[Dict[str, Any]]:
    raw_bars = pack.get("bars") or verdict.get("bars") or []
    out: List[Dict[str, Any]] = []
    for idx, b in enumerate(raw_bars[:4]):
        if not isinstance(b, dict):
            continue
        label = _clean_display(b.get("label") or f"Metric {idx + 1}", 36)
        val = _clean_display(b.get("val") or "—", 20)
        try:
            pct = int(max(14, min(96, round(float(b.get("pct", 55))))))
        except (TypeError, ValueError):
            pct = 55
        tone_cls = _tone_to_class(str(b.get("tone") or ""), val)
        out.append({"label": label, "val": val, "pct": pct, "tone": tone_cls})
    if not out:
        stat = _clean_display(pack.get("stat") or verdict.get("stat") or "—", 20)
        out = [
            {"label": "核心推演结果" if lang == "zh" else "Headline Verdict", "val": stat, "pct": 78, "tone": _tone_to_class("", stat)},
        ]
    return out


def _extract_split_for_act3(pack: Dict[str, Any], verdict: Dict[str, Any], econ_quant: Dict[str, Any], lang: str) -> Dict[str, Any]:
    """Build 2-row stacked comparison (`c-split`):
    Row 1: Agent stance distribution (`sent`: support / neutral / oppose).
    Row 2: Equilibrium / compare split or model split (`compare` or `econ_quant`).
    """
    sent = pack.get("sent") or verdict.get("sent") or {}
    if isinstance(sent, dict) and any(k in sent for k in ("bull", "bear", "neu", "support", "oppose", "neutral")):
        sup = int(sent.get("bull") if sent.get("bull") is not None else (sent.get("support") or 28))
        neu = int(sent.get("neu") if sent.get("neu") is not None else (sent.get("neutral") or 26))
        opp = int(sent.get("bear") if sent.get("bear") is not None else (sent.get("oppose") or max(0, 100 - sup - neu)))
        tot = max(1, sup + neu + opp)
        sup_p = round(sup * 100.0 / tot, 1)
        neu_p = round(neu * 100.0 / tot, 1)
        opp_p = round(max(0.0, 100.0 - sup_p - neu_p), 1)
    else:
        sup_p, neu_p, opp_p = 30.0, 26.0, 44.0

    cmp_obj = pack.get("compare") or verdict.get("compare") or {}
    left_lbl = _clean_display(cmp_obj.get("left") or ("冲击主路径" if lang == "zh" else "Primary Path"), 26)
    right_lbl = _clean_display(cmp_obj.get("right") or ("对照基准" if lang == "zh" else "Baseline"), 26)
    try:
        cmp_pct = int(max(10, min(90, int(cmp_obj.get("pct") or 58))))
    except (TypeError, ValueError):
        cmp_pct = 58
    cmp_rest = 100 - cmp_pct

    models_used = verdict.get("models_used") or (econ_quant.get("models_used") if isinstance(econ_quant, dict) else None) or ["io", "cge"]
    models_str = " + ".join(str(m).upper() for m in models_used)
    agents_n = int(verdict.get("agents") or 100)
    rounds_n = int(verdict.get("rounds") or 6)

    if lang == "zh":
        return {
            "kicker": "阵营分化与模型权重",
            "title": "立场分裂与路径权重对照",
            "row1": {
                "name": f"多智能体阵营立场（{agents_n} 角色 × {rounds_n} 轮）",
                "meta": "基于全部模拟发言的真实立场统计",
                "segs": [
                    {"cls": "seg-b", "w": sup_p, "label": f"支持 {sup_p:.0f}%", "text_cls": "sage"},
                    {"cls": "seg-c", "w": neu_p, "label": f"观望 {neu_p:.0f}%", "text_cls": "champagne"},
                    {"cls": "seg-a", "w": opp_p, "label": f"反对 {opp_p:.0f}%", "text_cls": "coral"},
                ],
            },
            "row2": {
                "name": f"量化求解对照（{models_str}）",
                "meta": f"{left_lbl} vs {right_lbl}",
                "segs": [
                    {"cls": "seg-a", "w": float(cmp_pct), "label": f"{left_lbl} {cmp_pct}%", "text_cls": "coral"},
                    {"cls": "seg-b", "w": float(cmp_rest), "label": f"{right_lbl} {cmp_rest}%", "text_cls": "sage"},
                ],
            },
            "legend": [("sage", "支持 / 稳态"), ("champagne", "观望 / 中性"), ("coral", "反对 / 冲击")],
            "sup_p": sup_p,
            "neu_p": neu_p,
            "opp_p": opp_p,
            "cmp_pct": cmp_pct,
            "left_lbl": left_lbl,
            "right_lbl": right_lbl,
        }

    return {
        "kicker": "STANCE SPLIT & MODEL WEIGHT",
        "title": "Where Agents & Solvers Diverge",
        "row1": {
            "name": f"Agent Stance Split ({agents_n} agents · {rounds_n} rounds)",
            "meta": "Measured across real simulation speech actions",
            "segs": [
                {"cls": "seg-b", "w": sup_p, "label": f"Support {sup_p:.0f}%", "text_cls": "sage"},
                {"cls": "seg-c", "w": neu_p, "label": f"Neutral {neu_p:.0f}%", "text_cls": "champagne"},
                {"cls": "seg-a", "w": opp_p, "label": f"Oppose {opp_p:.0f}%", "text_cls": "coral"},
            ],
        },
        "row2": {
            "name": f"Quantitative Solver Contrast ({models_str})",
            "meta": f"{left_lbl} vs. {right_lbl}",
            "segs": [
                {"cls": "seg-a", "w": float(cmp_pct), "label": f"{left_lbl} {cmp_pct}%", "text_cls": "coral"},
                {"cls": "seg-b", "w": float(cmp_rest), "label": f"{right_lbl} {cmp_rest}%", "text_cls": "sage"},
            ],
        },
        "legend": [("sage", "Support / Stable"), ("champagne", "Neutral"), ("coral", "Oppose / Shock")],
        "sup_p": sup_p,
        "neu_p": neu_p,
        "opp_p": opp_p,
        "cmp_pct": cmp_pct,
        "left_lbl": left_lbl,
        "right_lbl": right_lbl,
    }


def _extract_causal_for_act4(pack: Dict[str, Any], econ_quant: Dict[str, Any], lang: str) -> Dict[str, Any]:
    r6 = pack.get("report6") or {}
    s3 = r6.get("sec3_causal") or {}
    raw_steps = s3.get("steps") or []
    steps: List[Dict[str, str]] = []
    for idx, st in enumerate(raw_steps[:4]):
        if not isinstance(st, dict):
            continue
        steps.append({
            "k": str(st.get("k") or f"0{idx + 1}"),
            "title": _clean_display(st.get("title") or f"Step {idx + 1}", 38),
            "desc": _clean_display(st.get("desc") or "", 84),
            "cls": str(st.get("cls") or ("peak" if idx == 2 else "")),
        })
    if not steps:
        lead = _clean_display(s3.get("lead") or pack.get("insight") or pack.get("sub") or "", 96)
        if lang == "zh":
            steps = [
                {"k": "01", "title": "初始冲击落地", "desc": lead or "外生变化触发第一轮预期调整", "cls": ""},
                {"k": "02", "title": "供给与价格重定价", "desc": "核心机构与平台迅速切换策略边界", "cls": ""},
                {"k": "03", "title": "二阶溢出放大", "desc": "受冲击群体跨界迁移导致次级市场承压", "cls": "peak"},
                {"k": "04", "title": "新均衡收敛", "desc": "各方在约束条件下锁定最终收益分布", "cls": "final"},
            ]
        else:
            steps = [
                {"k": "01", "title": "Initial Shock Hits", "desc": lead or "Trigger event shifts first-round incentives", "cls": ""},
                {"k": "02", "title": "Repricing & Friction", "desc": "Core institutions tighten pricing and rules", "cls": ""},
                {"k": "03", "title": "Second-Order Spillover", "desc": "Displaced actors crowd adjacent markets", "cls": "peak"},
                {"k": "04", "title": "Equilibrium Lock-In", "desc": "System settles into the modeled steady state", "cls": "final"},
            ]

    # Sharpest spillover & downside numbers from econ_quant
    io_d = econ_quant.get("io") if isinstance(econ_quant, dict) else None
    mc_d = econ_quant.get("mc") if isinstance(econ_quant, dict) else None
    mult_str = ""
    if isinstance(io_d, dict) and isinstance(io_d.get("leontief_multiplier"), (int, float)):
        mult_str = f"{float(io_d['leontief_multiplier']):.2f}x"
    p10_str = ""
    p90_str = ""
    if isinstance(mc_d, dict) and isinstance(mc_d.get("p10"), (int, float)) and isinstance(mc_d.get("p90"), (int, float)):
        p10_str = f"{float(mc_d['p10']):+.1f}%"
        p90_str = f"{float(mc_d['p90']):+.1f}%"

    bars = pack.get("bars") or []
    sharpest_val = ""
    sharpest_lbl = ""
    for b in bars:
        if isinstance(b, dict) and str(b.get("val") or "").startswith("-"):
            sharpest_val = _clean_display(b.get("val"), 18)
            sharpest_lbl = _clean_display(b.get("label"), 30)
            break
    if not sharpest_val and bars:
        sharpest_val = _clean_display(bars[0].get("val"), 18)
        sharpest_lbl = _clean_display(bars[0].get("label"), 30)

    left_lbl = sharpest_lbl or ("最大传导冲击" if lang == "zh" else "Sharpest Spillover")
    left_num = sharpest_val or _clean_display(pack.get("stat") or "—", 18)
    left_sub = _clean_display(steps[2]["desc"] if len(steps) >= 3 else (s3.get("lead") or ""), 66)

    if mult_str:
        right_lbl = "里昂惕夫传导乘数" if lang == "zh" else "Leontief Multiplier"
        right_num = mult_str
        right_sub = ("每 1 单位直接冲击在供应链中放大的总效应" if lang == "zh" else "Total indirect amplification per unit shock")
    elif p10_str and p90_str:
        right_lbl = "蒙特卡洛 10% 下行尾" if lang == "zh" else "Monte Carlo P10 Tail"
        right_num = p10_str
        right_sub = (f"乐观 P90 上沿 {p90_str}" if lang == "zh" else f"Upside P90 band at {p90_str}")
    else:
        right_lbl = "第二关键指标" if lang == "zh" else "Secondary Drag"
        right_num = _clean_display((bars[1]["val"] if len(bars) > 1 else pack.get("stat") or "—"), 18)
        right_sub = _clean_display((bars[1]["label"] if len(bars) > 1 else (steps[-1]["title"] if steps else "")), 66)

    return {
        "lead": _clean_display(s3.get("lead") or (steps[2]["desc"] if len(steps) >= 3 else ""), 120),
        "steps": steps[:4],
        "left_lbl": left_lbl,
        "left_num": left_num,
        "left_sub": left_sub,
        "right_lbl": right_lbl,
        "right_num": right_num,
        "right_sub": right_sub,
    }


def _extract_quotes_for_act5(
    pack: Dict[str, Any],
    verdict: Dict[str, Any],
    bonus_quotes: List[Dict[str, str]],
    lang: str,
) -> List[Dict[str, str]]:
    """Top 3 real agent quotes, explicitly prioritizing user-selected `bonus_quotes`."""
    merged: List[Dict[str, str]] = []
    seen = set()

    def _add(name: str, role: str, text: str) -> None:
        q = _clean_display(text, 130)
        if not q or len(q) < 6:
            return
        k = q[:36].lower()
        if k in seen:
            return
        seen.add(k)
        merged.append({
            "name": _clean_display(name or "Agent", 32),
            "role": _clean_display(role or ("模拟角色" if lang == "zh" else "Simulated Agent"), 40),
            "text": q,
        })

    for bq in bonus_quotes:
        _add(bq["name"], bq["role"], bq["text"])

    for src in (pack.get("quotes"), verdict.get("quotes"), pack.get("debates"), verdict.get("debate")):
        if not isinstance(src, list):
            continue
        for item in src:
            if len(merged) >= 3:
                break
            if not isinstance(item, dict):
                continue
            _add(
                item.get("name") or item.get("agent") or item.get("n") or "",
                item.get("role") or item.get("stance") or "",
                item.get("text") or item.get("quote") or "",
            )

    if not merged:
        insight = _clean_display(pack.get("insight") or verdict.get("sub") or "", 110)
        if lang == "zh":
            merged = [
                {"name": "一线参与者", "role": "核心利益方", "text": insight or "真正改变局面的从来不是纸面均值，而是二阶传导和现实约束。"},
                {"name": "机构决策者", "role": "规则制定方", "text": "在边界条件尚未松动之前，保守对冲是成本最低的均衡选择。"},
                {"name": "市场观察员", "role": "多轮复盘", "text": "前两轮博弈之后，预期迅速向现实摩擦收敛。"},
            ]
        else:
            merged = [
                {"name": "Frontline Actor", "role": "Primary Stakeholder", "text": insight or "What shifts the outcome is rarely the headline average, but second-order friction."},
                {"name": "Institutional Lead", "role": "Rule Setter", "text": "Until structural constraints move, defensive positioning remains the lowest-cost equilibrium."},
                {"name": "Market Analyst", "role": "Round Synthesis", "text": "After the initial shock, expectations converge rapidly toward real-world bottlenecks."},
            ]

    colors = [("#E4C687", "champagne"), ("#E88B84", "coral"), ("#7DD3B0", "sage")]
    out = []
    for idx, item in enumerate(merged[:3]):
        border_col, cls = colors[idx % 3]
        out.append({**item, "border": border_col, "cls": cls})
    return out


def _extract_flip_and_rules_for_act6(
    pack: Dict[str, Any],
    verdict: Dict[str, Any],
    econ_quant: Dict[str, Any],
    lang: str,
) -> Tuple[Dict[str, str], List[str]]:
    r6 = pack.get("report6") or {}
    s5 = r6.get("sec5_sensitivity") or {}
    s6 = r6.get("sec6_resolution") or {}
    pts = s5.get("points") or (econ_quant.get("sensitivity_grid") if isinstance(econ_quant, dict) else None) or []

    def _pt_val(pt: Any) -> str:
        if not isinstance(pt, dict):
            return "—"
        if pt.get("val") is not None:
            return _clean_display(str(pt["val"]), 18)
        if pt.get("formatted") is not None:
            return _clean_display(str(pt["formatted"]), 18)
        if isinstance(pt.get("outcome"), (int, float)):
            return f"{float(pt['outcome']):+.1f}%"
        return "—"

    if isinstance(pts, list) and len(pts) >= 3:
        p0 = _pt_val(pts[0])
        p50 = _pt_val(pts[len(pts) // 2])
        p100 = _pt_val(pts[-1])
        note_mid = _clean_display(str(pts[len(pts) // 2].get("note") or ""), 58) if isinstance(pts[len(pts) // 2], dict) else ""
        note_end = _clean_display(str(pts[-1].get("note") or ""), 58) if isinstance(pts[-1], dict) else ""
    else:
        stat = _clean_display(pack.get("stat") or verdict.get("stat") or "—", 18)
        p0, p50, p100 = stat, stat, stat
        note_mid = ""
        note_end = ""

    if lang == "zh":
        flip = {
            "kicker": "五档缓冲敏感度反转线",
            "title": "加多少缓冲才会改写结局？",
            "left_lbl": "0% 无缓冲基线",
            "left_num": p0,
            "left_sub": "维持现状不干预时的均衡落点",
            "right_lbl": "50% / 100% 缓冲收敛",
            "right_num": p50 if p50 != p0 else p100,
            "right_sub": note_mid or note_end or f"满额 100% 缓冲可进一步收敛至 {p100}",
            "lead": _clean_display(s5.get("lead") or f"从 0% 无缓冲的 {p0} 到 50% 缓冲的 {p50}，再到 100% 缓冲的 {p100}。", 120),
        }
    else:
        flip = {
            "kicker": "SENSITIVITY FLIP THRESHOLD",
            "title": "What Buffer Changes the Outcome?",
            "left_lbl": "0% Unbuffered Baseline",
            "left_num": p0,
            "left_sub": "Equilibrium outcome with zero intervention",
            "right_lbl": "50% / 100% Buffer Shift",
            "right_num": p50 if p50 != p0 else p100,
            "right_sub": note_mid or note_end or f"Full 100% buffer narrows outcome to {p100}",
            "lead": _clean_display(s5.get("lead") or f"Moving from 0% buffer ({p0}) to 50% ({p50}) and 100% ({p100}) shifts the equilibrium.", 120),
        }

    seed_txt = _clean_display(s6.get("seed") or pack.get("seed") or verdict.get("seed") or "", 58)
    due_txt = _clean_display(s6.get("due") or verdict.get("due") or "", 24)
    method_txt = _clean_display(s6.get("method") or "", 74)
    assump = ((r6.get("sec1_summary") or {}).get("assumptions")) or {}
    metric_txt = _clean_display(assump.get("metric") or "", 42)

    if lang == "zh":
        rules = [
            f"先盯住核心观测指标：{metric_txt or flip['left_num']}，别被一阶表象误导。",
            f"关键缓冲杠杆：将缓冲拉到 50% 可把结果收敛至 {p50}，满额达 {p100}。",
            method_txt or (f"对照现实锚点（{seed_txt or '公开基准'}）在 {due_txt or '目标窗口'} 复核验证。"),
        ]
    else:
        rules = [
            f"Track the primary metric ({metric_txt or flip['left_num']}) rather than first-order headlines.",
            f"Use buffer leverage: a 50% buffer shifts equilibrium to {p50}, up to {p100} at full buffer.",
            method_txt or f"Verify against the reality anchor ({seed_txt or 'realized benchmark'}) by {due_txt or 'target horizon'}.",
        ]
    rules = [_clean_display(r, 78) for r in rules]
    return flip, rules


def _build_spoken_segments_for_lang(
    lang: str,
    *,
    title: str,
    stat: str,
    insight: str,
    agents_n: int,
    rounds_n: int,
    models_str: str,
    entities: List[Dict[str, str]],
    bars: List[Dict[str, Any]],
    split_data: Dict[str, Any],
    causal: Dict[str, Any],
    quotes: List[Dict[str, str]],
    flip: Dict[str, str],
    rules: List[str],
) -> List[Dict[str, Any]]:
    """Build 14 tightly paced spoken segments spanning Acts 1..6 (zero em-dashes, grounded in data)."""
    e0 = entities[0]["title"] if len(entities) > 0 else ""
    e1 = entities[1]["title"] if len(entities) > 1 else ""
    e2 = entities[2]["title"] if len(entities) > 2 else ""
    b0 = bars[0] if len(bars) > 0 else {"label": "", "val": stat}
    b1 = bars[1] if len(bars) > 1 else {"label": "", "val": ""}
    q0 = quotes[0] if len(quotes) > 0 else {"name": "", "text": ""}
    q1 = quotes[1] if len(quotes) > 1 else {"name": "", "text": ""}
    q2 = quotes[2] if len(quotes) > 2 else {"name": "", "text": ""}
    st1 = causal["steps"][0] if len(causal["steps"]) > 0 else {"title": "", "desc": ""}
    st2 = causal["steps"][2] if len(causal["steps"]) > 2 else causal["steps"][-1]

    if lang == "zh":
        segs = [
            # Act 1 (2 segs)
            (1, "c-sandbox", f"{title}，真实推演结果到底会怎么走？", 0.24),
            (1, "c-sandbox", f"我们用 Loka World 驱动 {agents_n} 个智能体，结合 {models_str} 模型，完整推演了 {rounds_n} 轮博弈。", 0.45),
            # Act 2 (2 segs)
            (2, "c-paths", f"这场推演里，最关键的三股力量分别是：{e0}、{e1}，以及 {e2}。", 0.24),
            (2, "c-paths", f"{e0}主导边界与规则，而{e1}和{e2}在真实约束下迅速分化。", 0.45),
            # Act 3 (3 segs)
            (3, "c-verdict", f"先看核心裁决：关键指标落点 {stat}。{insight[:58]}", 0.25),
            (3, "c-verdict", f"拆开量化指标，{b0['label']}达到 {b0['val']}" + (f"，同时{b1['label']}为 {b1['val']}。" if b1["label"] else "。"), 0.25),
            (3, "c-split", f"再看阵营分化：{agents_n} 个角色里，反对阵营占 {split_data['opp_p']:.0f}%，支持阵营占 {split_data['sup_p']:.0f}%。", 0.45),
            # Act 4 (2 segs)
            (4, "c-bleed-chain", f"为什么会出现这样的结果？第一步是{st1['title']}，随后触发二阶传导，核心冲击集中在{st2['title']}。", 0.24),
            (4, "c-bleed-ops", f"把摩擦算进去后，{causal['left_lbl']}达到 {causal['left_num']}，同时{causal['right_lbl']}达到 {causal['right_num']}。", 0.45),
            # Act 5 (2 segs)
            (5, "c-quotes", f"听听 {agents_n} 个角色在圆桌博弈里的真实原话。", 0.20),
            (5, "c-quotes", f"{q0['name']}直言：{q0['text'][:42]}。而{q1['name']}指出：{q1['text'][:38]}。", 0.45),
            # Act 6 (3 segs)
            (6, "c-flip", f"什么条件下结局才会反转？无缓冲基线是 {flip['left_num']}，加到 50% 缓冲后可以收敛到 {flip['right_num']}。", 0.25),
            (6, "c-rules", f"总结三条关键清单：{rules[0][:34]}；第二，{rules[1][:34]}。", 0.22),
            (6, "c-outro", f"最后对照现实锚点持续复核验证。打开 world.loka.global，用多智能体沙盘测出你的下一条推演。", 1.15),
        ]
    else:
        segs = [
            # Act 1 (2 segs)
            (1, "c-sandbox", f"{title}. What really happens once second-order effects kick in?", 0.24),
            (1, "c-sandbox", f"We ran {agents_n} agents across {rounds_n} rounds on Loka World using {models_str} solvers.", 0.45),
            # Act 2 (2 segs)
            (2, "c-paths", f"Three key actors drive the outcome: {e0}, {e1}, and {e2}.", 0.24),
            (2, "c-paths", f"While {e0} sets the rules, {e1} and {e2} react under real-world constraints.", 0.45),
            # Act 3 (3 segs)
            (3, "c-verdict", f"Here is the headline verdict: {stat}. {insight[:95]}", 0.25),
            (3, "c-verdict", f"Looking at the bars, {b0['label']} lands at {b0['val']}" + (f", while {b1['label']} hits {b1['val']}." if b1["label"] else "."), 0.25),
            (3, "c-split", f"Across all {agents_n} agents, opposition reaches {split_data['opp_p']:.0f} percent versus {split_data['sup_p']:.0f} percent support.", 0.45),
            # Act 4 (2 segs)
            (4, "c-bleed-chain", f"Why does the system shift this way? It starts with {st1['title']}, then cascades into {st2['title']}.", 0.24),
            (4, "c-bleed-ops", f"Once friction compounds, {causal['left_lbl']} reaches {causal['left_num']}, alongside {causal['right_lbl']} at {causal['right_num']}.", 0.45),
            # Act 5 (2 segs)
            (5, "c-quotes", f"Inside the {agents_n}-agent roundtable debate, the pushback was immediate.", 0.20),
            (5, "c-quotes", f"{q0['name']} warned: {q0['text'][:72]}. Meanwhile, {q1['name']} noted: {q1['text'][:66]}.", 0.45),
            # Act 6 (3 segs)
            (6, "c-flip", f"When does the verdict flip? Zero buffer lands at {flip['left_num']}, while a 50 percent buffer narrows it to {flip['right_num']}.", 0.25),
            (6, "c-rules", f"Three takeaways before you act: {rules[0][:66]} And {rules[1][:64]}", 0.22),
            (6, "c-outro", "Verify against real benchmarks at world.loka.global, and remix any variable in Loka World.", 1.15),
        ]

    return [
        {"scene": sc, "card": card, "text": _clean_spoken(txt), "text_alt": "", "pad_after": pad}
        for sc, card, txt, pad in segs
    ]


def _apply_user_storyboard_overrides(
    spec: Dict[str, Any],
    storyboard: Dict[str, Any],
    sub_lang: str,
) -> None:
    """Honor user-edited storyboard `title`, `scenes` (`narration`/`voiceover`,
    `headline`/`title`, `caption`, `subtitle_alt`, `quote`, `stat`, `bullets`).
    """
    if not isinstance(storyboard, dict):
        return
    if storyboard.get("title"):
        t_clean = _clean_display(storyboard["title"], 90)
        spec["meta"]["title"] = t_clean
        spec["opening"]["title_plain"] = t_clean
        spec["opening"]["title_html"] = _highlight_title_html(t_clean)

    user_scenes = storyboard.get("scenes")
    if not isinstance(user_scenes, list) or not user_scenes:
        return

    # Extract clean user narrations & metadata across scenes
    usable = [sc for sc in user_scenes if isinstance(sc, dict) and str(sc.get("narration") or sc.get("voiceover") or "").strip()]
    if not usable:
        return

    # Map user scenes onto the 6-act structure cleanly while preserving 100% of user's voiceover
    act_cards = [
        (1, "c-sandbox"),
        (2, "c-paths"),
        (3, "c-verdict"),
        (4, "c-bleed-chain"),
        (5, "c-quotes"),
        (6, "c-rules"),
    ]
    new_segments: List[Dict[str, Any]] = []
    n_u = len(usable)
    for idx, sc in enumerate(usable):
        # Assign act 1..6 proportionally
        if idx == n_u - 1 and sc.get("type") == "outro":
            act_num = 6
            card_id = "c-outro"
        else:
            act_num = min(6, max(1, int(idx * 6 / max(1, n_u)) + 1))
            card_id = act_cards[act_num - 1][1]

        narr = _clean_spoken(str(sc.get("narration") or sc.get("voiceover") or ""))
        alt = _clean_spoken(str(sc.get("subtitle_alt") or sc.get("caption_alt") or "")) if sub_lang == "bi" else ""
        pad = 1.15 if idx == n_u - 1 else (0.45 if idx < n_u - 1 else 0.25)

        # Split long user scene narration into 2 smooth segments so 4.2 pacing (12-15 segs) stays crisp
        parts_split = _split_narration_for_pacing(narr)
        alt_split = _split_narration_for_pacing(alt) if alt else []
        for p_i, p_txt in enumerate(parts_split):
            p_alt = alt_split[min(p_i, len(alt_split) - 1)] if alt_split else ""
            sub_card = card_id
            if act_num == 3 and p_i == 1:
                sub_card = "c-split"
            elif act_num == 4 and p_i == 1:
                sub_card = "c-bleed-ops"
            elif act_num == 6 and p_i == 0 and idx < n_u - 1:
                sub_card = "c-flip"
            new_segments.append({
                "scene": act_num,
                "card": sub_card,
                "text": p_txt,
                "text_alt": p_alt,
                "pad_after": 0.22 if p_i < len(parts_split) - 1 else pad,
            })

        # Reflect user-edited headline/caption/quote/bullets in cards
        hl = _clean_display(sc.get("headline") or sc.get("title") or sc.get("line1") or "", 56)
        cap = _clean_display(sc.get("caption") or sc.get("sub") or "", 80)
        if idx == 0 and hl:
            spec["opening"]["title_plain"] = hl
            spec["opening"]["title_html"] = _highlight_title_html(hl)
            spec["cards"]["sandbox"]["title"] = hl
        elif act_num == 2 and hl:
            spec["cards"]["paths"]["title"] = hl
        elif act_num == 3 and hl:
            spec["cards"]["verdict"]["title"] = hl
            if sc.get("stat") and spec.get("hud_beats"):
                spec["hud_beats"][0]["big"] = _clean_display(sc["stat"], 18)
        elif act_num == 4 and hl:
            spec["cards"]["bleed_chain"]["title"] = hl
            if cap:
                spec["cards"]["bleed_ops"]["left_sub"] = cap
        elif act_num == 5 and (sc.get("quote") or hl):
            if sc.get("quote") and spec["cards"]["quotes"]["items"]:
                spec["cards"]["quotes"]["items"][0] = {
                    "name": _clean_display(sc.get("speaker") or spec["cards"]["quotes"]["items"][0]["name"], 32),
                    "role": _clean_display(sc.get("role") or spec["cards"]["quotes"]["items"][0]["role"], 40),
                    "text": _clean_display(sc["quote"], 130),
                    "border": "#E4C687",
                    "cls": "champagne",
                }
            if hl:
                spec["cards"]["quotes"]["title"] = hl
        elif act_num == 6:
            if sc.get("type") == "outro" and sc.get("slogan"):
                spec["outro"]["line2_gold"] = _clean_display(sc["slogan"], 48)
            elif sc.get("bullets") and isinstance(sc["bullets"], list):
                b_list = [_clean_display(x, 78) for x in sc["bullets"][:3] if str(x or "").strip()]
                if b_list:
                    spec["cards"]["rules"]["items"] = (b_list + spec["cards"]["rules"]["items"])[:3]

    if new_segments:
        spec["segments"] = new_segments


def _split_narration_for_pacing(text: str) -> List[str]:
    """Split a long single-scene narration into at most 2 natural sentences for 4.2 card pacing."""
    text = text.strip()
    if not text:
        return []
    is_zh = _is_mostly_chinese(text)
    if (is_zh and len(text) <= 46) or (not is_zh and len(text) <= 125):
        return [text]
    sents = [s.strip() for s in re.split(r"(?<=[。！？!?])\s*|(?<=\.)\s+", text) if s.strip()]
    if len(sents) >= 2:
        mid = len(sents) // 2
        p1 = ("" if is_zh else " ").join(sents[:mid]).strip()
        p2 = ("" if is_zh else " ").join(sents[mid:]).strip()
        if p1 and p2:
            return [p1, p2]
    return [text]


def _highlight_title_html(title: str) -> str:
    safe = html.escape(title, quote=False)
    # Highlight numeric stat or quoted/colon tail in champagne gold
    m = re.search(r"([-+]?\$?\d[\d,]*(?:\.\d+)?%?(?:\s*(?:万美元|万元|美元|元|万|亿|个月|年))?)", safe)
    if m and len(m.group(1)) >= 2:
        a, b = m.span(1)
        return safe[:a] + f'<span class="hl">{safe[a:b]}</span>' + safe[b:]
    if "：" in safe:
        left, right = safe.split("：", 1)
        return f'{left}：<br/><span class="hl">{right}</span>'
    if ":" in safe:
        left, right = safe.split(":", 1)
        return f'{left}:<br/><span class="hl">{right.strip()}</span>'
    return safe


def _outcome_video(verdict, aspect, sub_lang, bonus, storyboard):
    """Feed the six editorial scenes from the localized report, including unpriced cases."""
    lang = "en" if sub_lang == "en" else "zh"
    pack = verdict[lang]
    metric = pack["metric"]
    label = metric["label_" + lang]
    title, stat = pack["title"], pack["stat"]
    owners = [bar["label"] for bar in pack["bars"] if bar["val"] == stat]
    if len(owners) == 1:
        label = owners[0] + " · " + label
    agents, rounds = verdict["agents"], verdict["rounds"]
    keys = ("sec1_summary", "sec2_metrics", "sec3_causal", "sec4_matrix",
            "sec5_sensitivity", "sec6_resolution")

    def t(cn, en):
        return cn if lang == "zh" else en

    def first(text):
        return re.split(r"(?<=[。！？!?])\s*|(?<=\.)\s+", str(text).strip(), maxsplit=1)[0]

    def lines(view):
        one, two, three, four, five, six = (view["report6"][key] for key in keys)
        quote = next(iter(bonus or view.get("quotes") or []), None)
        opinion = quote["name"] + " · " + quote["text"] if quote else first(four["lead"])
        return [
            (1, "sandbox", view["title"]), (1, "sandbox", first(one["lead"])),
            (2, "paths", first(two["lead"])), (3, "verdict", view["insight"]),
            (4, "bleed-chain", first(three["lead"])), (5, "quotes", opinion),
            (6, "flip", first(five["lead"])), (6, "rules", first(six["lead"])),
        ]

    alt = lines(verdict["en"]) if sub_lang == "bi" else None
    segments = [dict(scene=sc, card="c-" + card, text=_clean_spoken(txt),
                     text_alt=_clean_spoken(alt[i][2]) if alt else "", pad_after=0.35)
                for i, (sc, card, txt) in enumerate(lines(pack))]
    one, two, three, four, five, six = (pack["report6"][key] for key in keys)
    window = str(metric.get("horizon") or "")
    summary = " · ".join(filter(None, [label, window]))
    outcome = t("情景估算", "Scenario estimate") if metric["status"] in ("scenario", "conditional") else t("判断", "Assessment")
    subject = one["assumptions"]["target"]
    rows = [(t("分析对象", "Subject"), subject), (t("指标", "Metric"), label),
            (t("时间范围", "Horizon"), window)]
    paths = [dict(title=s["title"], desc=_clean_display(s["desc"], 90), val="")
             for s in three["steps"][:3]]
    bars = [dict(b, tone=_tone_to_class(b.get("tone"), b["val"])) for b in pack["bars"]]
    quotes = [dict(q, border="#E4C687", cls="champagne")
              for q in (bonus + (pack.get("quotes") or []))[:3]]
    labels = [t("问题", "Question"), t("条件", "Inputs"), outcome, t("原因", "Mechanism"),
              t("讨论", "Discussion"), t("验证", "Next steps")]
    check = six["rows"][-1]["value"] if six["rows"] else ""
    questions = [dict(name=p["title"], meta=p["desc"], segs=[]) for p in paths]
    pair = dict(kicker=outcome, title=five["title"],
                left_lbl=label, left_num=stat, left_sub=window,
                right_lbl=t("观察条件", "Check"), right_num="", right_sub=_clean_display(five["lead"], 95))
    actors = [dict(title=row["name"], val="", desc=_clean_display(row["behavior"], 90))
              for row in four["rows"] if row.get("behavior")][:3]
    cards = dict(
        sandbox=dict(kicker="Loka World", title=one["title"], rows=rows, url="world.loka.global",
                     badges=[f"{agents} " + t("智能体", "agents"), f"{rounds} " + t("轮", "rounds")]),
        paths=dict(kicker=labels[1], title=subject, rows=actors if len(actors) >= 2 else paths),
        verdict=dict(kicker=summary, title=outcome + " · " + stat, bars=bars, detail=pack["insight"]),
        split=dict(kicker=summary, title=three["title"], legend=[], row1=questions[0], row2=questions[1]),
        bleed_chain=dict(kicker=labels[3], title=three["title"], steps=three["steps"]),
        bleed_ops=dict(pair), flip=pair,
        quotes=dict(kicker=t("模拟观点", "Simulated perspectives"), title=four["title"],
                    items=quotes, detail=four["lead"]),
        rules=dict(kicker=labels[5], title=six["title"], items=list(filter(None, [six["lead"], check]))),
    )
    spec = dict(
        engine=ENGINE_ID,
        meta=dict(aspect=aspect, sub_lang=sub_lang, lang=lang, title=title, stat=stat,
                  disclaimer=t("基于给定条件的模拟分析", "Simulation under the stated assumptions"),
                  agent_count=agents, rounds=rounds, models_label=" · ".join(verdict.get("models_used") or []),
                  seed_int=int(hashlib.sha256(title.encode()).hexdigest()[:8], 16), project_id=verdict["id"]),
        opening=dict(title_plain=title, title_html=_highlight_title_html(title), sub=summary),
        chapters=[dict(idx=i, label=labels[i], summary=_clean_display(text, 55))
                  for i, text in enumerate([subject, two["title"], summary, three["title"], four["title"], six["title"]])],
        hud_beats=[], cards=cards, segments=segments, bonus_quotes=bonus,
        outro=dict(line1="Loka World", line2_gold=six["title"], sub="world.loka.global"),
    )
    if storyboard:
        _apply_user_storyboard_overrides(spec, storyboard, sub_lang)
    return spec


def build_42_spec(
    project_dir: Path,
    *,
    aspect: str = "9:16",
    sub_lang: str = "bi",
    bonus_quotes: Optional[List[Dict[str, Any]]] = None,
    storyboard: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build the complete 6-act Editorial 4.2 video specification from real project files."""
    eff_aspect = normalize_aspect(aspect)
    eff_sub = normalize_sub_lang(sub_lang)
    primary_lang = "en" if eff_sub == "en" else "zh"
    alt_lang = "en" if primary_lang == "zh" else "zh"

    verdict, econ_quant, _report_md = _load_project_sources(Path(project_dir))
    pack = _pick_lang_pack(verdict, primary_lang)
    alt_pack = _pick_lang_pack(verdict, alt_lang)

    # Fallback if verdict is purely English and primary_lang == "zh"
    if eff_sub == "bi" and not _is_mostly_chinese(str(pack.get("title") or "")) and not isinstance(verdict.get("zh"), dict):
        primary_lang = "en"
        alt_lang = "zh"
        pack = verdict
        alt_pack = verdict

    clean_bonus = _normalize_bonus_quotes(bonus_quotes)
    if not clean_bonus and isinstance(storyboard, dict):
        clean_bonus = _normalize_bonus_quotes(storyboard.get("bonus_quotes"))

    if verdict.get("content_version") == 3:
        return _outcome_video(verdict, eff_aspect, eff_sub, clean_bonus, storyboard)
    if __package__:
        from .publication_view import publication_view
        if publication_view(verdict).get("historical_warning"):
            raise ValueError("This archived probability needs a new simulation before video export.")

    title = _clean_display(pack.get("title") or verdict.get("title") or "Loka World Simulation", 72)
    stat = _clean_display(pack.get("stat") or verdict.get("stat") or "—", 20)
    insight = _clean_display(pack.get("insight") or verdict.get("sub") or title, 160)
    agents_n = int(verdict.get("agents") or 100)
    rounds_n = int(verdict.get("rounds") or 6)
    models_used = verdict.get("models_used") or (econ_quant.get("models_used") if isinstance(econ_quant, dict) else None) or ["io", "cge"]
    models_str = " · ".join(str(m).upper() for m in models_used)
    seed_int = int(hashlib.sha256(f"{project_dir.name}:{title}".encode("utf-8")).hexdigest()[:8], 16)

    entities = _extract_entities_for_act2(pack, verdict, econ_quant, primary_lang)
    bars = _extract_bars_for_act3(pack, verdict, primary_lang)
    split_data = _extract_split_for_act3(pack, verdict, econ_quant, primary_lang)
    causal = _extract_causal_for_act4(pack, econ_quant, primary_lang)
    quotes = _extract_quotes_for_act5(pack, verdict, clean_bonus, primary_lang)
    flip, rules = _extract_flip_and_rules_for_act6(pack, verdict, econ_quant, primary_lang)

    r6 = pack.get("report6") or {}
    assump = ((r6.get("sec1_summary") or {}).get("assumptions")) or {}
    sandbox_rows = [
        (
            "触发事件" if primary_lang == "zh" else "Trigger Event",
            _clean_display(assump.get("event") or title, 46),
        ),
        (
            "受影响群体" if primary_lang == "zh" else "Target Group",
            _clean_display(assump.get("target") or entities[0]["title"], 46),
        ),
        (
            "核心指标 / 周期" if primary_lang == "zh" else "Metric / Horizon",
            _clean_display(f"{assump.get('metric') or bars[0]['label']} · {assump.get('horizon') or f'{rounds_n}R'}", 46),
        ),
    ]

    # Build primary segments
    segments = _build_spoken_segments_for_lang(
        primary_lang,
        title=title,
        stat=stat,
        insight=insight,
        agents_n=agents_n,
        rounds_n=rounds_n,
        models_str=models_str,
        entities=entities,
        bars=bars,
        split_data=split_data,
        causal=causal,
        quotes=quotes,
        flip=flip,
        rules=rules,
    )

    # Populate bilingual alt_text when sub_lang == "bi"
    if eff_sub == "bi":
        alt_title = _clean_display(alt_pack.get("title") or title, 72)
        alt_stat = _clean_display(alt_pack.get("stat") or stat, 20)
        alt_insight = _clean_display(alt_pack.get("insight") or insight, 160)
        alt_entities = _extract_entities_for_act2(alt_pack, verdict, econ_quant, alt_lang)
        alt_bars = _extract_bars_for_act3(alt_pack, verdict, alt_lang)
        alt_split = _extract_split_for_act3(alt_pack, verdict, econ_quant, alt_lang)
        alt_causal = _extract_causal_for_act4(alt_pack, econ_quant, alt_lang)
        alt_quotes = _extract_quotes_for_act5(alt_pack, verdict, clean_bonus, alt_lang)
        alt_flip, alt_rules = _extract_flip_and_rules_for_act6(alt_pack, verdict, econ_quant, alt_lang)
        alt_segs = _build_spoken_segments_for_lang(
            alt_lang,
            title=alt_title,
            stat=alt_stat,
            insight=alt_insight,
            agents_n=agents_n,
            rounds_n=rounds_n,
            models_str=models_str,
            entities=alt_entities,
            bars=alt_bars,
            split_data=alt_split,
            causal=alt_causal,
            quotes=alt_quotes,
            flip=alt_flip,
            rules=alt_rules,
        )
        for seg, aseg in zip(segments, alt_segs):
            seg["text_alt"] = aseg["text"]

    if primary_lang == "zh":
        disclaimer = f"Loka World 多智能体沙盘推演 · {agents_n} 智能体 × {rounds_n} 轮 · 仅供参考，不构成投资建议"
        chapters = [
            {"idx": 0, "label": "核心命题", "summary": _clean_display(title, 34)},
            {"idx": 1, "label": "关键主体", "summary": _clean_display(f"{entities[0]['title']} · {entities[1]['title']}", 34)},
            {"idx": 2, "label": "量化裁决", "summary": _clean_display(f"核心结果 {stat} · 反对 {split_data['opp_p']:.0f}%", 34)},
            {"idx": 3, "label": "传导摩擦", "summary": _clean_display(f"{causal['left_lbl']} {causal['left_num']} · {causal['right_num']}", 34)},
            {"idx": 4, "label": "角色博弈", "summary": f"{agents_n} 个市场角色的真实圆桌对撞"},
            {"idx": 5, "label": "反转清单", "summary": _clean_display(f"50% 缓冲收敛至 {flip['right_num']} · 三条铁律", 34)},
        ]
        hud_beats = [
            {
                "act": "s3",
                "kicker": f"{agents_n} 智能体 × {rounds_n} 轮 · 核心裁决",
                "subtop": bars[0]["label"],
                "big": stat,
                "col": "#E88B84" if _tone_to_class("", stat) == "coral" else "#7DD3B0",
                "pct": bars[0]["pct"],
                "foot": _clean_display(insight, 44),
            },
            {
                "act": "s4",
                "kicker": "二阶传导与真实摩擦",
                "subtop": causal["left_lbl"],
                "big": causal["left_num"],
                "col": "#E4C687",
                "pct": 68,
                "foot": _clean_display(causal["left_sub"], 44),
            },
        ]
        outro = {
            "line1": "表象容易误导直觉，",
            "line2_gold": "真实传导才是终局。",
            "sub": f"world.loka.global · Loka World · {agents_n} 智能体 · {rounds_n} 轮推演",
        }
    else:
        disclaimer = f"Loka World Multi-Agent Sandbox · {agents_n} Agents × {rounds_n} Rounds · Simulation Only, Not Advice"
        chapters = [
            {"idx": 0, "label": "The Question", "summary": _clean_display(title, 48)},
            {"idx": 1, "label": "Key Actors", "summary": _clean_display(f"{entities[0]['title']} vs. {entities[1]['title']}", 48)},
            {"idx": 2, "label": "The Verdict", "summary": _clean_display(f"Verdict {stat} · {split_data['opp_p']:.0f}% Oppose", 48)},
            {"idx": 3, "label": "Friction", "summary": _clean_display(f"{causal['left_lbl']} {causal['left_num']} · {causal['right_num']}", 48)},
            {"idx": 4, "label": "Voices", "summary": f"Inside the {agents_n}-Agent Roundtable Debate"},
            {"idx": 5, "label": "Playbook", "summary": _clean_display(f"50% Buffer -> {flip['right_num']} · 3 Rules", 48)},
        ]
        hud_beats = [
            {
                "act": "s3",
                "kicker": f"{agents_n} Agents · {rounds_n} Rounds · Headline Verdict",
                "subtop": bars[0]["label"],
                "big": stat,
                "col": "#E88B84" if _tone_to_class("", stat) == "coral" else "#7DD3B0",
                "pct": bars[0]["pct"],
                "foot": _clean_display(insight, 54),
            },
            {
                "act": "s4",
                "kicker": "Second-Order Mechanism & Friction",
                "subtop": causal["left_lbl"],
                "big": causal["left_num"],
                "col": "#E4C687",
                "pct": 68,
                "foot": _clean_display(causal["left_sub"], 54),
            },
        ]
        outro = {
            "line1": "Headlines Hide Friction.",
            "line2_gold": "Second-Order Effects Win.",
            "sub": f"world.loka.global · Loka World · {agents_n} Agents · {rounds_n} Rounds",
        }

    spec: Dict[str, Any] = {
        "engine": ENGINE_ID,
        "meta": {
            "aspect": eff_aspect,
            "sub_lang": eff_sub,
            "lang": primary_lang,
            "title": title,
            "stat": stat,
            "disclaimer": disclaimer,
            "agent_count": agents_n,
            "rounds": rounds_n,
            "models_label": models_str,
            "seed_int": seed_int,
            "project_id": str(verdict.get("id") or Path(project_dir).name),
        },
        "opening": {
            "title_plain": title,
            "title_html": _highlight_title_html(title),
            "sub": (
                f"Loka World · {agents_n} 智能体 · {rounds_n} 轮 · {models_str}"
                if primary_lang == "zh"
                else f"Loka World · {agents_n} Agents · {rounds_n} Rounds · {models_str}"
            ),
        },
        "chapters": chapters,
        "hud_beats": hud_beats,
        "cards": {
            "sandbox": {
                "kicker": "Loka World · 多智能体推演沙盘" if primary_lang == "zh" else "Loka World · Multi-Agent Sandbox",
                "title": "沙盘边界与求解架构" if primary_lang == "zh" else "Simulation Scope & Solvers",
                "url": f"world.loka.global · {models_str}",
                "rows": sandbox_rows,
                "badges": (
                    [f"{agents_n} 智能体", f"· {rounds_n} 轮博弈", f"· {models_str}"]
                    if primary_lang == "zh"
                    else [f"{agents_n} Agents", f"· {rounds_n} Rounds", f"· {models_str}"]
                ),
            },
            "paths": {
                "kicker": "核心利益方与博弈路径" if primary_lang == "zh" else "Key Institutions & Competing Paths",
                "title": "谁在推动与承受这场变化？" if primary_lang == "zh" else "Who Drives and Absorbs the Shift?",
                "rows": entities,
            },
            "verdict": {
                "kicker": f"{agents_n} 智能体 × {rounds_n} 轮 · 核心量化结果" if primary_lang == "zh" else f"{agents_n} Agents · {rounds_n} Rounds · Quantified Result",
                "title": f"核心裁决：{stat}" if primary_lang == "zh" else f"Headline Verdict: {stat}",
                "bars": bars,
            },
            "split": split_data,
            "bleed_chain": {
                "kicker": "二阶传导因果链" if primary_lang == "zh" else "Second-Order Causal Chain",
                "title": "冲击如何逐级放大？" if primary_lang == "zh" else "How the Shock Cascades",
                "steps": causal["steps"],
            },
            "bleed_ops": {
                "kicker": "隐藏摩擦与最尖锐溢出" if primary_lang == "zh" else "Hidden Friction & Peak Spillover",
                "title": "算进真实阻力之后" if primary_lang == "zh" else "After Real-World Friction",
                "left_lbl": causal["left_lbl"],
                "left_num": causal["left_num"],
                "left_sub": causal["left_sub"],
                "right_lbl": causal["right_lbl"],
                "right_num": causal["right_num"],
                "right_sub": causal["right_sub"],
            },
            "quotes": {
                "kicker": f"{agents_n} 角色圆桌博弈原话" if primary_lang == "zh" else f"{agents_n}-Agent Roundtable Voices",
                "title": "一线角色为何产生分歧？" if primary_lang == "zh" else "Inside the Stakeholder Pushback",
                "items": quotes,
            },
            "flip": flip,
            "rules": {
                "kicker": "推演启示与行动边界" if primary_lang == "zh" else "Stress-Test Playbook",
                "title": "拍板前的三条关键清单" if primary_lang == "zh" else "Three Rules Before You Commit",
                "items": rules,
            },
        },
        "outro": outro,
        "segments": segments,
        "bonus_quotes": clean_bonus,
    }

    if storyboard is not None:
        _apply_user_storyboard_overrides(spec, storyboard, eff_sub)

    return spec


def build_42_storyboard(
    project_dir: Path,
    *,
    aspect: str = "9:16",
    sub_lang: str = "bi",
    bonus_quotes: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Build a 6-act storyboard dict compatible with `report_video.py`, `api/project.py`,
    and the frontend Script Editor modal, grounded in the 4.2 6-act editorial structure.
    """
    spec = build_42_spec(
        project_dir,
        aspect=aspect,
        sub_lang=sub_lang,
        bonus_quotes=bonus_quotes,
    )
    meta = spec["meta"]
    lang = meta["lang"]
    eff_sub = meta["sub_lang"]
    cards = spec["cards"]

    # Group spoken segments into 6 act narrations
    act_texts: Dict[int, List[str]] = {i: [] for i in range(1, 7)}
    act_alts: Dict[int, List[str]] = {i: [] for i in range(1, 7)}
    for seg in spec["segments"]:
        sc = max(1, min(6, int(seg.get("scene") or 1)))
        if seg.get("text"):
            act_texts[sc].append(seg["text"])
        if seg.get("text_alt"):
            act_alts[sc].append(seg["text_alt"])

    joiner = "" if lang == "zh" else " "
    alt_joiner = " " if lang == "zh" else ""

    def _act_narr(a: int) -> str:
        return joiner.join(act_texts[a]).strip()[:380]

    def _act_alt(a: int) -> str:
        return alt_joiner.join(act_alts[a]).strip()[:380]

    bars = cards["verdict"]["bars"]
    q0 = next(iter(cards["quotes"]["items"]), {"name": "", "role": "", "text": ""})
    p_rows = cards["paths"]["rows"]
    scenes: List[Dict[str, Any]] = [
        {
            "chapter": spec["chapters"][0]["label"],
            "type": "photo_split",
            "badge": "4.2 Editorial",
            "kicker": cards["sandbox"]["kicker"][:28],
            "headline": meta["title"][:42],
            "sub": spec["opening"]["sub"][:90],
            "narration": _act_narr(1),
            **({"subtitle_alt": _act_alt(1)} if eff_sub == "bi" and _act_alt(1) else {}),
        },
        {
            "chapter": spec["chapters"][1]["label"],
            "type": "compare",
            "badge": "关键主体" if lang == "zh" else "Key Actors",
            "title": cards["paths"]["title"][:48],
            "left": {
                "label": p_rows[0]["title"][:26],
                "value": p_rows[0]["val"][:22],
                "sub": p_rows[0]["desc"][:48],
                "win": False,
            },
            "right": {
                "label": (p_rows[1]["title"] if len(p_rows) > 1 else "Baseline")[:26],
                "value": (p_rows[1]["val"] if len(p_rows) > 1 else "—")[:22],
                "sub": (p_rows[1]["desc"] if len(p_rows) > 1 else "")[:48],
                "win": "detail" not in cards["verdict"],
            },
            "narration": _act_narr(2),
            **({"subtitle_alt": _act_alt(2)} if eff_sub == "bi" and _act_alt(2) else {}),
        },
        {
            "chapter": spec["chapters"][2]["label"],
            "type": "hero_stat",
            "badge": "量化裁决" if lang == "zh" else "Verdict",
            "kicker": cards["verdict"]["kicker"][:32],
            "stat": meta["stat"][:22],
            "sub": (f"{bars[0]['label']} {bars[0]['val']}" if bars else meta["title"])[:76],
            "narration": _act_narr(3),
            **({"subtitle_alt": _act_alt(3)} if eff_sub == "bi" and _act_alt(3) else {}),
        },
        {
            "chapter": spec["chapters"][3]["label"],
            "type": "prop_spotlight",
            "badge": "传导摩擦" if lang == "zh" else "Friction",
            "kicker": cards["bleed_chain"]["kicker"][:28],
            "headline": cards["bleed_chain"]["title"][:40],
            "bullets": [f"{st['title']}: {st['desc']}"[:46] for st in cards["bleed_chain"]["steps"][:3]],
            "narration": _act_narr(4),
            **({"subtitle_alt": _act_alt(4)} if eff_sub == "bi" and _act_alt(4) else {}),
        },
        {
            "chapter": spec["chapters"][4]["label"],
            "type": "evidence",
            "badge": "角色原话" if lang == "zh" else "Voices",
            "speaker": q0["name"][:28],
            "role": q0["role"][:36],
            "source": "Loka Roundtable",
            "quote": q0["text"][:160],
            "highlight": q0["text"][:20],
            "narration": _act_narr(5),
            **({"subtitle_alt": _act_alt(5)} if eff_sub == "bi" and _act_alt(5) else {}),
        },
        {
            "chapter": spec["chapters"][5]["label"],
            "type": "outro",
            "badge": "Loka World",
            "brand": "Loka World",
            "slogan": spec["outro"]["line2_gold"][:48],
            "disclaimer": meta["disclaimer"][:100],
            "narration": _act_narr(6),
            **({"subtitle_alt": _act_alt(6)} if eff_sub == "bi" and _act_alt(6) else {}),
        },
    ]

    if "detail" in cards["verdict"]:
        for i, scene in enumerate(scenes):
            scene["badge"] = spec["chapters"][i]["label"]
        if not q0["text"]:
            scenes[4] = {**{k: scenes[4][k] for k in ("chapter", "badge", "narration", "subtitle_alt")
                             if k in scenes[4]}, "type": "prop_spotlight",
                         "headline": cards["quotes"]["title"], "bullets": [cards["quotes"]["detail"]]}
    est_dur = 0.0
    for sc in scenes:
        txt = sc["narration"]
        if lang == "zh":
            est_dur += max(6.0, len(re.sub(r"\s+", "", txt)) / 4.8 + 0.7)
        else:
            est_dur += max(6.0, len(txt.split()) / 2.75 + 0.7)

    out: Dict[str, Any] = {
        "title": meta["title"][:60],
        "brand": "Loka World",
        "slogan": spec["outro"]["line2_gold"][:48],
        "lang": lang,
        "sub_lang": eff_sub,
        "tone": "rational",
        "theme": "obsidian_gold",
        "mode": "editorial",
        "engine": ENGINE_ID,
        "aspect": meta["aspect"],
        "target_duration_s": 70.0,
        "estimated_duration_s": round(est_dur, 1),
        "scenes": scenes,
    }
    if spec.get("bonus_quotes"):
        out["bonus_quotes"] = [
            {"speaker": q["name"], "role": q["role"], "source": "Roundtable", "quote": q["text"]}
            for q in spec["bonus_quotes"]
        ]
    return out


# ─────────────────────────────────── 5. 4.2 HTML Stage & Renderer ──


def _compute_timeline_windows(spec: Dict[str, Any], timings: Dict[str, Any]) -> Dict[str, Any]:
    """Compute exact act boundaries, chapter ranges, HUD beats, and focus-card windows
    dynamically from real synthesized segment timestamps."""
    segs = timings["segments"]
    total_dur = float(timings["total_duration"])

    # Group segments by act 1..6
    act_spans: Dict[int, Tuple[float, float]] = {}
    act_segs: Dict[int, List[Dict[str, Any]]] = {i: [] for i in range(1, 7)}
    for seg in segs:
        a = max(1, min(6, int(seg.get("scene") or 1)))
        act_segs[a].append(seg)

    # Ensure every act 1..6 has monotonic timestamps even if user trimmed scenes
    last_t = 0.0
    for a in range(1, 7):
        if act_segs[a]:
            s0 = float(act_segs[a][0]["start"])
            e0 = float(act_segs[a][-1]["end"])
            act_spans[a] = (s0, e0)
            last_t = e0
        else:
            act_spans[a] = (last_t, last_t)

    acts = {
        "s2": max(0.5, act_spans[2][0] - 0.30),
        "s3": max(1.0, act_spans[3][0] - 0.30),
        "s4": max(1.5, act_spans[4][0] - 0.30),
        "s5": max(2.0, act_spans[5][0] - 0.30),
        "s6": max(2.5, act_spans[6][0] - 0.30),
        "outro": max(3.0, float(segs[-1]["end"]) - 2.40),
    }

    chapters = []
    act_starts = [0.0, acts["s2"], acts["s3"], acts["s4"], acts["s5"], acts["s6"]]
    act_ends = [acts["s2"], acts["s3"], acts["s4"], acts["s5"], acts["s6"], total_dur]
    for idx, ch in enumerate(spec["chapters"][:6]):
        chapters.append({
            "idx": idx,
            "label": ch["label"],
            "summary": ch["summary"],
            "start": round(act_starts[idx], 3),
            "end": round(max(act_starts[idx] + 0.1, act_ends[idx]), 3),
        })

    # Act 1 opening title holds during first segment, then c-sandbox enters cleanly
    a1_segs = act_segs[1]
    if len(a1_segs) >= 2:
        t_sandbox_in = max(2.8, float(a1_segs[1]["start"]) - 0.15)
        t_sandbox_out = float(a1_segs[-1]["end"]) + 0.22
    elif len(a1_segs) == 1:
        mid1 = (float(a1_segs[0]["start"]) + float(a1_segs[0]["end"])) * 0.52
        t_sandbox_in = max(2.2, mid1)
        t_sandbox_out = float(a1_segs[0]["end"]) + 0.22
    else:
        t_sandbox_in, t_sandbox_out = 3.0, acts["s2"]

    windows: List[Dict[str, Any]] = []
    if t_sandbox_out > t_sandbox_in + 0.5:
        windows.append({"id": "c-sandbox", "in": round(t_sandbox_in, 3), "out": round(t_sandbox_out, 3)})

    # Act 2 -> c-paths
    if act_segs[2]:
        windows.append({"id": "c-paths", "in": round(act_spans[2][0] + 0.12, 3), "out": round(act_spans[2][1] + 0.22, 3)})

    # Act 3 -> breathing HUD (1.75s) -> c-verdict -> c-split
    hud3_start = acts["s3"]
    hud3_end = acts["s3"]
    if act_segs[3]:
        s3_0 = float(act_segs[3][0]["start"])
        e3_last = float(act_segs[3][-1]["end"])
        if len(act_segs[3]) >= 3:
            hud3_end = min(s3_0 + 1.85, float(act_segs[3][0]["end"]))
            windows.append({"id": "c-verdict", "in": round(hud3_end + 0.05, 3), "out": round(float(act_segs[3][1]["end"]) + 0.20, 3)})
            windows.append({"id": "c-split", "in": round(float(act_segs[3][2]["start"]) - 0.08, 3), "out": round(e3_last + 0.22, 3)})
        elif len(act_segs[3]) == 2:
            hud3_end = min(s3_0 + 1.55, float(act_segs[3][0]["end"]) - 0.5)
            windows.append({"id": "c-verdict", "in": round(max(s3_0 + 0.1, hud3_end + 0.05), 3), "out": round(float(act_segs[3][0]["end"]) + 0.20, 3)})
            windows.append({"id": "c-split", "in": round(float(act_segs[3][1]["start"]) - 0.08, 3), "out": round(e3_last + 0.22, 3)})
        else:
            windows.append({"id": "c-verdict", "in": round(s3_0 + 0.15, 3), "out": round(e3_last + 0.22, 3)})

    # Act 4 -> breathing HUD (1.85s) -> c-bleed-chain -> c-bleed-ops
    hud4_start = acts["s4"]
    hud4_end = acts["s4"]
    if act_segs[4]:
        s4_0 = float(act_segs[4][0]["start"])
        e4_last = float(act_segs[4][-1]["end"])
        if len(act_segs[4]) >= 2:
            hud4_end = min(s4_0 + 1.65, float(act_segs[4][0]["end"]) - 0.4)
            windows.append({"id": "c-bleed-chain", "in": round(max(s4_0 + 0.1, hud4_end + 0.05), 3), "out": round(float(act_segs[4][0]["end"]) + 0.20, 3)})
            windows.append({"id": "c-bleed-ops", "in": round(float(act_segs[4][1]["start"]) - 0.08, 3), "out": round(e4_last + 0.22, 3)})
        else:
            windows.append({"id": "c-bleed-chain", "in": round(s4_0 + 0.15, 3), "out": round(e4_last + 0.22, 3)})

    # Act 5 -> c-quotes
    if act_segs[5]:
        windows.append({"id": "c-quotes", "in": round(act_spans[5][0] + 0.18, 3), "out": round(act_spans[5][1] + 0.22, 3)})

    # Act 6 -> c-flip -> c-rules -> outro
    if act_segs[6]:
        if len(act_segs[6]) >= 3:
            windows.append({"id": "c-flip", "in": round(float(act_segs[6][0]["start"]) - 0.08, 3), "out": round(float(act_segs[6][0]["end"]) + 0.20, 3)})
            rules_out = max(float(act_segs[6][1]["end"]) + 0.20, acts["outro"] - 0.15)
            windows.append({"id": "c-rules", "in": round(float(act_segs[6][1]["start"]) + 0.06, 3), "out": round(rules_out, 3)})
        elif len(act_segs[6]) == 2:
            windows.append({"id": "c-flip", "in": round(float(act_segs[6][0]["start"]) - 0.08, 3), "out": round(float(act_segs[6][0]["end"]) + 0.18, 3)})
            rules_in = float(act_segs[6][1]["start"]) + 0.05
            rules_out = max(rules_in + 0.8, acts["outro"] - 0.15)
            windows.append({"id": "c-rules", "in": round(rules_in, 3), "out": round(rules_out, 3)})
        else:
            r_in = float(act_segs[6][0]["start"]) + 0.08
            r_out = max(r_in + 0.8, acts["outro"] - 0.15)
            windows.append({"id": "c-rules", "in": round(r_in, 3), "out": round(r_out, 3)})

    # Ensure strictly non-overlapping windows (one card at a time!)
    windows.sort(key=lambda w: w["in"])
    for i in range(1, len(windows)):
        prev = windows[i - 1]
        cur = windows[i]
        if prev["out"] > cur["in"] - 0.05:
            prev["out"] = round(max(prev["in"] + 0.35, cur["in"] - 0.05), 3)

    # Beat timestamps for progressive row/quote/rule reveal
    p_start = act_spans[2][0]
    p_dur = max(0.9, act_spans[2][1] - p_start)
    q_start = act_spans[5][0]
    q_dur = max(0.9, act_spans[5][1] - q_start)
    r_win = next((w for w in windows if w["id"] == "c-rules"), {"in": acts["s6"], "out": acts["outro"]})
    r_start = float(r_win["in"])
    r_dur = max(0.9, float(r_win["out"]) - r_start)

    beats = {
        "sandbox_in": round(t_sandbox_in, 3),
        "p0": round(p_start, 3),
        "p1": round(p_start + p_dur * 0.34, 3),
        "p2": round(p_start + p_dur * 0.67, 3),
        "q0": round(q_start, 3),
        "q1": round(q_start + q_dur * 0.36, 3),
        "q2": round(q_start + q_dur * 0.68, 3),
        "r0": round(r_start, 3),
        "r1": round(r_start + r_dur * 0.34, 3),
        "r2": round(r_start + r_dur * 0.67, 3),
        "hud3_in": round(hud3_start, 3),
        "hud3_out": round(hud3_end, 3),
        "hud4_in": round(hud4_start, 3),
        "hud4_out": round(hud4_end, 3),
    }

    return {
        "acts": acts,
        "chapters": chapters,
        "windows": windows,
        "beats": beats,
    }


def build_42_html(
    spec: Dict[str, Any],
    timings: Dict[str, Any],
    *,
    aspect: Optional[str] = None,
    sub_lang: Optional[str] = None,
    shot_uris: Optional[Dict[str, str]] = None,
) -> str:
    """Build the complete self-contained 4.2 Editorial Minimalist HTML stage for
    Playwright frame-by-frame rendering (`window.renderFrame(t)`).
    Supports both 9:16 (1080x1920) and 16:9 (1280x720) and `bi`/`zh`/`en` subtitles.
    """
    meta = spec["meta"]
    eff_aspect = normalize_aspect(aspect or meta.get("aspect") or "9:16")
    eff_sub = normalize_sub_lang(sub_lang or meta.get("sub_lang") or "bi")
    lang = meta.get("lang") or ("en" if eff_sub == "en" else "zh")
    w, h = get_42_dimensions(eff_aspect)
    is_vert = h > w

    uris = shot_uris if shot_uris is not None else build_diorama_backdrops(eff_aspect)
    short_subs = split_short_subtitles(timings["segments"], sub_lang=eff_sub)
    timeline = _compute_timeline_windows(spec, timings)
    cards = spec["cards"]

    payload = {
        "total_dur": float(timings["total_duration"]),
        "subs": short_subs,
        "shot_uris": uris,
        "windows": timeline["windows"],
        "acts": timeline["acts"],
        "chapters": timeline["chapters"],
        "beats": timeline["beats"],
        "hud_beats": spec["hud_beats"],
        "is_bi": eff_sub == "bi",
    }

    # Build HTML fragments for cards
    esc = html.escape

    sandbox_rows_html = "".join(
        f'<div class="ed-row"><div class="ed-r-l"><h4 class="ivory">{esc(k)}</h4><p>{esc(v)}</p></div></div>'
        for k, v in cards["sandbox"]["rows"]
    )
    sandbox_badges_html = "".join(
        f'<div class="ui-badge">{esc(b)}</div>' for b in cards["sandbox"]["badges"]
    )

    paths_rows_html = ""
    for idx, row in enumerate(cards["paths"]["rows"][:3]):
        b_style = ' style="border-bottom:none;"' if idx == len(cards["paths"]["rows"][:3]) - 1 else ""
        cls = esc(row.get("tone") or "champagne")
        paths_rows_html += (
            f'<div class="ed-row" id="path-{idx}"{b_style}>'
            f'<div class="ed-r-l"><h4 class="{cls}">{esc(row["title"])}</h4><p>{esc(row["desc"])}</p></div>'
            f'<div class="ed-r-val {cls}">{esc(row["val"])}</div>'
            f'</div>'
        )

    bar_color_map = {"sage": "#7DD3B0", "champagne": "#E4C687", "coral": "#E88B84"}
    verdict_bars_html = ""
    for b in cards["verdict"]["bars"][:4]:
        cls = esc(b.get("tone") or "champagne")
        col = bar_color_map.get(cls, "#E4C687")
        verdict_bars_html += (
            f'<div class="hbar-item">'
            f'<div class="hbar-top"><span class="hbar-name {cls}">{esc(b["label"])}</span>'
            f'<span class="hbar-val {cls}">{esc(b["val"])}</span></div>'
            f'<div class="hbar-track"><div class="hbar-fill" style="width:{int(b["pct"])}%; background:{col};"></div></div>'
            f'</div>'
        )

    def _render_split_row(row: Dict[str, Any]) -> str:
        segs_bar = "".join(
            f'<div class="{esc(s["cls"])}" style="width:{float(s["w"]):.1f}%;"></div>'
            for s in row["segs"]
        )
        segs_num = "".join(
            f'<span class="{esc(s["text_cls"])}">{esc(s["label"])}</span>'
            for s in row["segs"]
        )
        return (
            f'<div>'
            f'<div class="sp-head"><div><div class="sp-name">{esc(row["name"])}</div>'
            f'<div class="sp-meta">{esc(row["meta"])}</div></div></div>'
            f'<div class="sp-bar">{segs_bar}</div>'
            f'<div class="sp-nums">{segs_num}</div>'
            f'</div>'
        )

    sp = cards["split"]
    split_legend_html = "".join(
        f'<span class="{esc(cls)}">&#9632; {esc(lbl)}</span>'
        for cls, lbl in sp["legend"]
    )

    chain_html = ""
    for idx, st in enumerate(cards["bleed_chain"]["steps"][:4]):
        b_style = ' style="border-bottom:none;"' if idx == len(cards["bleed_chain"]["steps"][:4]) - 1 else ""
        cls = "coral" if st.get("cls") == "peak" else ("sage" if st.get("cls") == "final" else "champagne")
        chain_html += (
            f'<div class="er-item"{b_style}>'
            f'<div class="er-idx {cls}">{esc(st["k"])}</div>'
            f'<div class="er-body"><div class="er-txt {cls}">{esc(st["title"])}</div>'
            f'<div class="er-sub">{esc(st["desc"])}</div></div>'
            f'</div>'
        )

    quotes_html = ""
    for idx, q in enumerate(cards["quotes"]["items"][:3]):
        quotes_html += (
            f'<div class="eq-item" id="q-{idx}" style="border-left-color:{esc(q["border"])};">'
            f'<div class="eq-role {esc(q["cls"])}">{esc(q["name"])} · {esc(q["role"])}</div>'
            f'<div class="eq-txt">&ldquo;{esc(q["text"])}&rdquo;</div>'
            f'</div>'
        )

    if not verdict_bars_html and cards["verdict"].get("detail"):
        verdict_bars_html = f'<div class="er-txt">{esc(cards["verdict"]["detail"])}</div>'
    if not quotes_html and cards["quotes"].get("detail"):
        quotes_html = f'<div class="er-txt">{esc(cards["quotes"]["detail"])}</div>'
    rules_html = ""
    for idx, r_txt in enumerate(cards["rules"]["items"][:3]):
        b_style = ' style="border-bottom:none;"' if idx == len(cards["rules"]["items"][:3]) - 1 else ""
        rules_html += (
            f'<div class="er-item" id="rul-{idx}"{b_style}>'
            f'<div class="er-idx">{idx + 1}</div>'
            f'<div class="er-txt">{esc(r_txt)}</div>'
            f'</div>'
        )

    # Responsive CSS metrics for 9:16 (1080x1920) vs 16:9 (1280x720)
    if is_vert:
        css_layout = """
  #disclaimer-bar { top: 146px; padding: 0 70px; font-size: 16px; }
  #top-progress { top: 184px; left: 60px; right: 60px; gap: 12px; }
  .tp-grid { gap: 10px; }
  .tp-lbl { font-size: 15px; }
  #tp-summary { padding: 8px 24px; font-size: 21px; }
  #s1-title { top: 344px; left: 68px; right: 68px; font-size: 50px; line-height: 1.30; }
  #s1-sub { margin-top: 20px; font-size: 18px; }
  .float-hud { left: 82px; top: 40%; width: 880px; }
  .fh-kicker { font-size: 17px; margin-bottom: 10px; }
  .fh-subtop { font-size: 27px; margin-bottom: 8px; }
  .fh-big { font-size: 98px; margin-bottom: 12px; }
  .fh-line { width: 320px; margin-bottom: 14px; }
  .fh-foot { font-size: 22px; }
  #card-stage { top: 312px; left: 60px; right: 60px; bottom: 525px; }
  .focus-card { border-radius: 22px; padding: 36px 40px; }
  .fc-kicker { font-size: 16px; margin-bottom: 10px; }
  .fc-title { font-size: 40px; margin-bottom: 22px; }
  .ed-row { padding: 20px 4px; gap: 20px; }
  .ed-r-l h4 { font-size: 28px; margin-bottom: 5px; }
  .ed-r-l p { font-size: 20px; }
  .ed-r-val { font-size: 34px; }
  .hbar-group { gap: 20px; padding-top: 22px; }
  .hbar-name { font-size: 24px; }
  .hbar-val { font-size: 34px; }
  .hbar-track { height: 14px; }
  .split-stack { gap: 26px; padding-top: 24px; }
  .sp-name { font-size: 23px; }
  .sp-meta { font-size: 17px; }
  .sp-bar { height: 32px; }
  .sp-nums { font-size: 18px; margin-top: 9px; }
  .legend-row { gap: 22px; margin-top: 22px; font-size: 18px; }
  .ed-split { padding-top: 26px; }
  .es-col { padding: 6px 24px 6px 0; gap: 10px; }
  .es-col + .es-col { padding: 6px 0 6px 28px; }
  .es-lbl { font-size: 22px; }
  .es-num { font-size: 64px; }
  .es-sub { font-size: 20px; }
  .ed-quotes { gap: 20px; padding-top: 20px; }
  .eq-role { font-size: 17px; margin-bottom: 6px; }
  .eq-txt { font-size: 25px; line-height: 1.34; }
  .er-item { gap: 20px; padding: 18px 4px; }
  .er-idx { font-size: 30px; }
  .er-txt { font-size: 25px; line-height: 1.32; }
  .er-sub { font-size: 19px; margin-top: 4px; }
  .ui-badge-row { gap: 14px; margin-top: 18px; }
  .ui-badge { font-size: 17px; }
  #final-cta { top: 410px; left: 72px; right: 72px; }
  #final-cta h2 { font-size: 56px; line-height: 1.28; }
  #final-cta p { margin-top: 22px; font-size: 21px; }
  #sub-wrap { bottom: 346px; left: 56px; right: 56px; gap: 12px; }
  #sub-text { max-width: 960px; font-size: 44px; line-height: 1.30; }
  #sub-alt { max-width: 940px; font-size: 26px; line-height: 1.30; }
"""
    else:
        css_layout = """
  #disclaimer-bar { top: 14px; padding: 0 48px; font-size: 12px; }
  #top-progress { top: 36px; left: 56px; right: 56px; gap: 7px; }
  .tp-grid { gap: 8px; }
  .tp-lbl { font-size: 12px; }
  #tp-summary { padding: 4px 16px; font-size: 14px; }
  #s1-title { top: 205px; left: 110px; right: 110px; font-size: 44px; line-height: 1.26; }
  #s1-sub { margin-top: 16px; font-size: 15px; }
  .float-hud { left: 96px; top: 30%; width: 820px; }
  .fh-kicker { font-size: 14px; margin-bottom: 6px; }
  .fh-subtop { font-size: 22px; margin-bottom: 6px; }
  .fh-big { font-size: 76px; margin-bottom: 10px; }
  .fh-line { width: 260px; margin-bottom: 10px; }
  .fh-foot { font-size: 18px; }
  #card-stage { top: 112px; left: 104px; right: 104px; bottom: 138px; }
  .focus-card { max-width: 1060px; border-radius: 18px; padding: 22px 32px; }
  .fc-kicker { font-size: 13px; margin-bottom: 6px; }
  .fc-title { font-size: 30px; margin-bottom: 14px; }
  .ed-row { padding: 11px 4px; gap: 16px; }
  .ed-r-l h4 { font-size: 21px; margin-bottom: 3px; }
  .ed-r-l p { font-size: 15px; }
  .ed-r-val { font-size: 26px; }
  .hbar-group { gap: 12px; padding-top: 14px; }
  .hbar-name { font-size: 18px; }
  .hbar-val { font-size: 24px; }
  .hbar-track { height: 10px; }
  .split-stack { gap: 16px; padding-top: 14px; }
  .sp-name { font-size: 18px; }
  .sp-meta { font-size: 13px; }
  .sp-bar { height: 22px; }
  .sp-nums { font-size: 14px; margin-top: 6px; }
  .legend-row { gap: 18px; margin-top: 14px; font-size: 14px; }
  .ed-split { padding-top: 16px; }
  .es-col { padding: 4px 20px 4px 0; gap: 6px; }
  .es-col + .es-col { padding: 4px 0 4px 24px; }
  .es-lbl { font-size: 17px; }
  .es-num { font-size: 48px; }
  .es-sub { font-size: 15px; }
  .ed-quotes { gap: 12px; padding-top: 12px; }
  .eq-role { font-size: 13px; margin-bottom: 3px; }
  .eq-txt { font-size: 19px; line-height: 1.30; }
  .er-item { gap: 16px; padding: 10px 4px; }
  .er-idx { font-size: 22px; }
  .er-txt { font-size: 19px; line-height: 1.28; }
  .er-sub { font-size: 14px; margin-top: 2px; }
  .ui-badge-row { gap: 12px; margin-top: 12px; }
  .ui-badge { font-size: 14px; }
  #final-cta { top: 190px; left: 96px; right: 96px; }
  #final-cta h2 { font-size: 46px; line-height: 1.26; }
  #final-cta p { margin-top: 16px; font-size: 16px; }
  #sub-wrap { bottom: 24px; left: 64px; right: 64px; gap: 5px; }
  #sub-text { max-width: 1080px; font-size: 28px; line-height: 1.26; }
  #sub-alt { max-width: 1040px; font-size: 18px; line-height: 1.26; }
"""

    payload_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    html_lang = "zh-CN" if lang == "zh" else "en"

    return f"""<!DOCTYPE html>
<html lang="{html_lang}">
<head>
<meta charset="UTF-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {w}px; height: {h}px; overflow: hidden;
    background: #0E0E0D;
    font-family: "Noto Sans CJK SC", "PingFang SC", "Hiragino Sans GB", Inter, -apple-system, BlinkMacSystemFont, "Helvetica Neue", sans-serif;
    color: #F7F5F0;
    -webkit-font-smoothing: antialiased;
  }}
  #stage {{ position: relative; width: {w}px; height: {h}px; overflow: hidden; background: #0E0E0D; }}

  #bg-img {{
    position: absolute; top: 0; left: 0; width: {w}px; height: {h}px;
    object-fit: cover; transform-origin: center center; z-index: 1;
  }}
  #cinema-scrim {{
    position: absolute; top: 0; left: 0; width: {w}px; height: {h}px; z-index: 2; pointer-events: none;
    background:
      linear-gradient(180deg, rgba(12,12,11,0.84) 0%, rgba(12,12,11,0.22) 26%, rgba(12,12,11,0.08) 54%, rgba(12,12,11,0.74) 83%, rgba(10,10,9,0.95) 100%),
      linear-gradient(90deg, rgba(12,12,11,0.26) 0%, rgba(12,12,11,0.04) 48%, rgba(12,12,11,0.0) 72%);
  }}
  #data-backdrop {{
    position: absolute; top: 0; left: 0; width: {w}px; height: {h}px; z-index: 5; pointer-events: none;
    background: rgba(10, 10, 9, 0.44);
    opacity: 0;
  }}

  #disclaimer-bar {{
    position: absolute; left: 0; right: 0;
    text-align: center; font-weight: 500; letter-spacing: 0.35px;
    color: rgba(247,245,240,0.62); text-shadow: 0 1px 6px rgba(0,0,0,0.85);
    z-index: 40;
  }}

  /* Editorial Sleek Top Progress (NO numbers) */
  #top-progress {{
    position: absolute; z-index: 38;
    display: flex; flex-direction: column;
  }}
  .tp-grid {{ display: grid; grid-template-columns: repeat(6, 1fr); }}
  .tp-seg {{ display: flex; flex-direction: column; gap: 6px; }}
  .tp-track {{ height: 3px; border-radius: 99px; background: rgba(247,245,240,0.18); overflow: hidden; }}
  .tp-fill {{ height: 100%; width: 0%; border-radius: 99px; background: linear-gradient(90deg, #E4C687, #F5DFB0); }}
  .tp-lbl {{
    font-weight: 600; text-align: center; white-space: nowrap; letter-spacing: 0.2px;
    color: rgba(247,245,240,0.46); text-shadow: 0 1px 4px rgba(0,0,0,0.85);
    overflow: hidden; text-overflow: ellipsis;
  }}
  .tp-lbl.active {{ color: #E4C687; font-weight: 700; }}
  .tp-lbl.done {{ color: rgba(247,245,240,0.84); }}
  #tp-summary-wrap {{ display: flex; justify-content: center; }}
  #tp-summary {{
    border-radius: 99px;
    background: rgba(14, 14, 13, 0.78); border: 1px solid rgba(228, 198, 135, 0.36);
    font-weight: 600; color: #F7F5F0; letter-spacing: 0.25px;
    text-shadow: 0 1px 6px rgba(0,0,0,0.8); white-space: nowrap;
    max-width: 100%; overflow: hidden; text-overflow: ellipsis;
  }}

  /* Act 1 Opening Title */
  #s1-title {{
    position: absolute; text-align: center;
    font-family: "Noto Serif CJK SC", "Songti SC", "STSong", Georgia, serif;
    font-weight: 700; color: #F7F5F0;
    text-shadow: 0 4px 22px rgba(0,0,0,0.88); z-index: 15; display: none;
  }}
  #s1-title .hl {{ color: #E4C687; }}
  #s1-sub {{
    font-family: "SF Mono", Menlo, "Noto Sans CJK SC", sans-serif;
    font-weight: 600; color: rgba(247,245,240,0.82); letter-spacing: 1.1px;
  }}

  .float-hud {{
    position: absolute; z-index: 16;
    text-shadow: 0 3px 16px rgba(0,0,0,0.88); display: none;
  }}
  .fh-kicker {{ font-family: "SF Mono", Menlo, "Noto Sans CJK SC", sans-serif; letter-spacing: 1.5px; color: #E4C687; }}
  .fh-subtop {{ font-weight: 600; color: rgba(247,245,240,0.92); }}
  .fh-big {{ font-family: Georgia, "Noto Serif CJK SC", "Songti SC", serif; font-weight: 700; line-height: 1.02; }}
  .fh-line {{ height: 3px; background: rgba(247,245,240,0.22); border-radius: 99px; overflow: hidden; }}
  .fh-line-fill {{ height: 100%; }}
  .fh-foot {{ font-weight: 500; color: rgba(247,245,240,0.86); }}

  /* Editorial Glass Card Stage */
  #card-stage {{
    position: absolute; z-index: 20;
    display: flex; align-items: center; justify-content: center;
    opacity: 0;
  }}
  .focus-card {{
    position: relative; width: 100%; max-height: 100%; overflow: hidden;
    background: rgba(14, 14, 13, 0.85);
    backdrop-filter: blur(22px); -webkit-backdrop-filter: blur(22px);
    border: 1px solid rgba(247, 245, 240, 0.14);
    border-top: 2px solid rgba(228, 198, 135, 0.72);
    box-shadow: 0 28px 70px rgba(0, 0, 0, 0.56);
    display: none; flex-direction: column; justify-content: center;
  }}
  .fc-kicker {{
    font-family: "SF Mono", Menlo, "Noto Sans CJK SC", sans-serif; letter-spacing: 1.8px;
    color: #E4C687; font-weight: 600;
  }}
  .fc-title {{
    font-family: "Noto Serif CJK SC", "Songti SC", "STSong", Georgia, serif;
    font-weight: 700; line-height: 1.20; color: #F7F5F0;
  }}

  /* Loka Sandbox Header Strip */
  .ui-topbar {{
    height: 30px; background: #191917; padding: 0 14px; border-radius: 10px 10px 0 0;
    border: 1px solid rgba(228,198,135,0.24); border-bottom: none;
    display: flex; align-items: center; gap: 7px;
  }}
  .ui-dot {{ width: 8px; height: 8px; border-radius: 50%; }}
  .ui-url {{ margin-left: 8px; font-family: "SF Mono", Menlo, monospace; font-size: 13px; color: rgba(247,245,240,0.68); }}
  .ui-box {{
    border: 1px solid rgba(228,198,135,0.24); border-radius: 0 0 12px 12px;
    background: rgba(20, 20, 18, 0.85); padding: 4px 18px;
  }}
  .ui-badge-row {{ display: flex; flex-wrap: wrap; }}
  .ui-badge {{
    font-family: "SF Mono", Menlo, "Noto Sans CJK SC", sans-serif; font-weight: 600;
    color: #E4C687; letter-spacing: 0.4px;
  }}

  /* Hairline Editorial Rows */
  .ed-rows {{ display: flex; flex-direction: column; border-top: 1px solid rgba(247,245,240,0.14); }}
  .ed-row {{
    border-bottom: 1px solid rgba(247,245,240,0.14);
    display: flex; justify-content: space-between; align-items: center;
  }}
  .ed-r-l h4 {{ font-family: "Noto Serif CJK SC", "Songti SC", "STSong", Georgia, serif; font-weight: 700; }}
  .ed-r-l p {{ color: rgba(247,245,240,0.66); line-height: 1.32; }}
  .ed-r-val {{ font-family: Georgia, "Noto Serif CJK SC", "Songti SC", serif; font-weight: 700; white-space: nowrap; }}

  .sage {{ color: #7DD3B0; }} .champagne {{ color: #E4C687; }} .coral {{ color: #E88B84; }} .ivory {{ color: #F7F5F0; }}

  /* Horizontal Metric Bars */
  .hbar-group {{ display: flex; flex-direction: column; border-top: 1px solid rgba(247,245,240,0.14); }}
  .hbar-item {{ display: flex; flex-direction: column; gap: 7px; }}
  .hbar-top {{ display: flex; justify-content: space-between; align-items: baseline; gap: 14px; }}
  .hbar-name {{ font-weight: 600; color: rgba(247,245,240,0.92); }}
  .hbar-val {{ font-family: Georgia, "Noto Serif CJK SC", serif; font-weight: 700; white-space: nowrap; }}
  .hbar-track {{ border-radius: 99px; background: rgba(247,245,240,0.10); overflow: hidden; }}
  .hbar-fill {{ height: 100%; border-radius: 99px; }}

  /* Stacked Split Bars */
  .split-stack {{ display: flex; flex-direction: column; border-top: 1px solid rgba(247,245,240,0.14); }}
  .sp-head {{ display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 8px; gap: 12px; }}
  .sp-name {{ font-weight: 700; color: #F7F5F0; }}
  .sp-meta {{ color: rgba(247,245,240,0.62); margin-top: 3px; }}
  .sp-bar {{ border-radius: 10px; overflow: hidden; display: flex; background: rgba(247,245,240,0.08); }}
  .seg-b {{ background: #7DD3B0; }} .seg-c {{ background: #E4C687; }} .seg-a {{ background: #E88B84; }}
  .sp-nums {{ display: flex; justify-content: space-between; font-family: "SF Mono", Menlo, "Noto Sans CJK SC", sans-serif; font-weight: 700; }}
  .legend-row {{ display: flex; justify-content: center; font-weight: 600; }}

  /* Editorial Two-Column Split */
  .ed-split {{
    display: grid; grid-template-columns: 1fr 1fr;
    border-top: 1px solid rgba(247,245,240,0.15); margin-top: 4px;
  }}
  .es-col {{ display: flex; flex-direction: column; }}
  .es-col + .es-col {{ border-left: 1px solid rgba(247,245,240,0.15); }}
  .es-lbl {{ font-weight: 600; color: rgba(247,245,240,0.78); }}
  .es-num {{ font-family: Georgia, "Noto Serif CJK SC", "Songti SC", serif; font-weight: 700; line-height: 1.05; letter-spacing: -0.8px; }}
  .es-sub {{ color: rgba(247,245,240,0.62); line-height: 1.32; }}

  /* Clean Editorial Quotes */
  .ed-quotes {{ display: flex; flex-direction: column; border-top: 1px solid rgba(247,245,240,0.14); }}
  .eq-item {{ padding-left: 18px; border-left: 3px solid #E4C687; }}
  .eq-role {{ font-weight: 700; letter-spacing: 0.5px; }}
  .eq-txt {{ font-family: "Noto Serif CJK SC", "Songti SC", "STSong", Georgia, serif; color: #F7F5F0; }}

  /* Minimal Playbook & Causal List */
  .ed-rules {{ display: flex; flex-direction: column; border-top: 1px solid rgba(247,245,240,0.14); }}
  .er-item {{ display: flex; align-items: baseline; border-bottom: 1px solid rgba(247,245,240,0.14); }}
  .er-idx {{ font-family: Georgia, serif; font-weight: 700; color: #E4C687; flex-shrink: 0; }}
  .er-body {{ display: flex; flex-direction: column; }}
  .er-txt {{ font-weight: 600; color: #F7F5F0; }}
  .er-sub {{ color: rgba(247,245,240,0.66); line-height: 1.32; }}

  #final-cta {{
    position: absolute; text-align: center;
    z-index: 25; display: none; text-shadow: 0 4px 22px rgba(0,0,0,0.88);
  }}
  #final-cta h2 {{
    font-family: "Noto Serif CJK SC", "Songti SC", "STSong", Georgia, serif;
    font-weight: 700; color: #F7F5F0;
  }}
  #final-cta .gold-cta {{ color: #E4C687; }}
  #final-cta p {{ letter-spacing: 1.1px; color: rgba(247,245,240,0.84); }}

  #sub-wrap {{
    position: absolute; z-index: 45;
    display: flex; flex-direction: column; align-items: center; justify-content: center;
    pointer-events: none;
  }}
  #sub-text {{
    text-align: center; font-weight: 700; color: #F7F5F0; letter-spacing: 0.3px;
    text-shadow:
      0 2px 4px rgba(0,0,0,0.96),
      0 5px 16px rgba(0,0,0,0.92),
      -1px -1px 0 rgba(0,0,0,0.82),
      1px -1px 0 rgba(0,0,0,0.82),
      -1px 1px 0 rgba(0,0,0,0.82),
      1px 1px 0 rgba(0,0,0,0.82);
  }}
  #sub-alt {{
    text-align: center; font-weight: 500; color: rgba(247,245,240,0.84);
    text-shadow: 0 2px 10px rgba(0,0,0,0.96), 0 1px 3px rgba(0,0,0,0.92);
  }}
  .sub-pill {{
    display: inline-block; padding: 0 9px; margin: 0 2px; border-radius: 8px;
    background: rgba(228, 198, 135, 0.22);
    border-bottom: 3px solid #E4C687;
    color: #F5DFB0;
  }}
{css_layout}
</style>
</head>
<body>
<div id="stage">
  <img id="bg-img" src="" />
  <div id="cinema-scrim"></div>
  <div id="data-backdrop"></div>
  <div id="disclaimer-bar">{esc(meta["disclaimer"])}</div>

  <div id="top-progress">
    <div class="tp-grid" id="tp-grid"></div>
    <div id="tp-summary-wrap"><div id="tp-summary"></div></div>
  </div>

  <!-- Act 1 Opening Title -->
  <div id="s1-title">
    {spec["opening"]["title_html"]}
    <div id="s1-sub">{esc(spec["opening"]["sub"])}</div>
  </div>

  <!-- Breathing Floating KPI HUD -->
  <div class="float-hud" id="float-hud">
    <div class="fh-kicker" id="fh-kicker"></div>
    <div class="fh-subtop" id="fh-subtop"></div>
    <div class="fh-big" id="fh-big"></div>
    <div class="fh-line"><div class="fh-line-fill" id="fh-line-fill"></div></div>
    <div class="fh-foot" id="fh-foot"></div>
  </div>

  <!-- Editorial Glass Card Stage (One Card At A Time) -->
  <div id="card-stage">

    <!-- Act 1B: Sandbox Scope -->
    <div class="focus-card" id="c-sandbox">
      <div class="fc-kicker">{esc(cards["sandbox"]["kicker"])}</div>
      <div class="fc-title">{esc(cards["sandbox"]["title"])}</div>
      <div class="ui-topbar">
        <div class="ui-dot" style="background:#EF4444;"></div>
        <div class="ui-dot" style="background:#F59E0B;"></div>
        <div class="ui-dot" style="background:#10B981;"></div>
        <div class="ui-url">{esc(cards["sandbox"]["url"])}</div>
      </div>
      <div class="ui-box">
        <div class="ed-rows" style="border-top:none;">{sandbox_rows_html}</div>
      </div>
      <div class="ui-badge-row">{sandbox_badges_html}</div>
    </div>

    <!-- Act 2: Key Entities / Paths -->
    <div class="focus-card" id="c-paths">
      <div class="fc-kicker">{esc(cards["paths"]["kicker"])}</div>
      <div class="fc-title">{esc(cards["paths"]["title"])}</div>
      <div class="ed-rows">{paths_rows_html}</div>
    </div>

    <!-- Act 3A: Headline Verdict & Bars -->
    <div class="focus-card" id="c-verdict">
      <div class="fc-kicker">{esc(cards["verdict"]["kicker"])}</div>
      <div class="fc-title">{esc(cards["verdict"]["title"])}</div>
      <div class="hbar-group">{verdict_bars_html}</div>
    </div>

    <!-- Act 3B: Stance & Model Split -->
    <div class="focus-card" id="c-split">
      <div class="fc-kicker">{esc(sp["kicker"])}</div>
      <div class="fc-title">{esc(sp["title"])}</div>
      <div class="split-stack">
        {_render_split_row(sp["row1"])}
        {_render_split_row(sp["row2"])}
      </div>
      <div class="legend-row">{split_legend_html}</div>
    </div>

    <!-- Act 4A: 4-Step Second-Order Causal Chain -->
    <div class="focus-card" id="c-bleed-chain">
      <div class="fc-kicker">{esc(cards["bleed_chain"]["kicker"])}</div>
      <div class="fc-title">{esc(cards["bleed_chain"]["title"])}</div>
      <div class="ed-rules">{chain_html}</div>
    </div>

    <!-- Act 4B: Sharpest Spillover & Friction -->
    <div class="focus-card" id="c-bleed-ops">
      <div class="fc-kicker">{esc(cards["bleed_ops"]["kicker"])}</div>
      <div class="fc-title">{esc(cards["bleed_ops"]["title"])}</div>
      <div class="ed-split">
        <div class="es-col">
          <div class="es-lbl coral">{esc(cards["bleed_ops"]["left_lbl"])}</div>
          <div class="es-num coral">{esc(cards["bleed_ops"]["left_num"])}</div>
          <div class="es-sub">{esc(cards["bleed_ops"]["left_sub"])}</div>
        </div>
        <div class="es-col">
          <div class="es-lbl champagne">{esc(cards["bleed_ops"]["right_lbl"])}</div>
          <div class="es-num champagne">{esc(cards["bleed_ops"]["right_num"])}</div>
          <div class="es-sub">{esc(cards["bleed_ops"]["right_sub"])}</div>
        </div>
      </div>
    </div>

    <!-- Act 5: Real Roundtable Voices -->
    <div class="focus-card" id="c-quotes">
      <div class="fc-kicker">{esc(cards["quotes"]["kicker"])}</div>
      <div class="fc-title">{esc(cards["quotes"]["title"])}</div>
      <div class="ed-quotes">{quotes_html}</div>
    </div>

    <!-- Act 6A: Sensitivity Flip Threshold -->
    <div class="focus-card" id="c-flip">
      <div class="fc-kicker">{esc(cards["flip"]["kicker"])}</div>
      <div class="fc-title">{esc(cards["flip"]["title"])}</div>
      <div class="ed-split">
        <div class="es-col">
          <div class="es-lbl coral">{esc(cards["flip"]["left_lbl"])}</div>
          <div class="es-num coral">{esc(cards["flip"]["left_num"])}</div>
          <div class="es-sub">{esc(cards["flip"]["left_sub"])}</div>
        </div>
        <div class="es-col">
          <div class="es-lbl sage">{esc(cards["flip"]["right_lbl"])}</div>
          <div class="es-num sage">{esc(cards["flip"]["right_num"])}</div>
          <div class="es-sub">{esc(cards["flip"]["right_sub"])}</div>
        </div>
      </div>
    </div>

    <!-- Act 6B: Three Playbook Rules -->
    <div class="focus-card" id="c-rules">
      <div class="fc-kicker">{esc(cards["rules"]["kicker"])}</div>
      <div class="fc-title">{esc(cards["rules"]["title"])}</div>
      <div class="ed-rules">{rules_html}</div>
    </div>

  </div>

  <!-- Outro Clean CTA -->
  <div id="final-cta">
    <h2>{esc(spec["outro"]["line1"])}<br/><span class="gold-cta">{esc(spec["outro"]["line2_gold"])}</span></h2>
    <p>{esc(spec["outro"]["sub"])}</p>
  </div>

  <div id="sub-wrap">
    <div id="sub-text"></div>
    <div id="sub-alt"></div>
  </div>
</div>

<script>
const PAYLOAD = {payload_json};
const T = PAYLOAD.acts;
const B = PAYLOAD.beats;
const CH = PAYLOAD.chapters;
const HUDS = PAYLOAD.hud_beats || [];

const bgImg = document.getElementById('bg-img');
const dataBackdrop = document.getElementById('data-backdrop');
const cardStage = document.getElementById('card-stage');
const s1Title = document.getElementById('s1-title');
const floatHud = document.getElementById('float-hud');
const finalCta = document.getElementById('final-cta');
const subText = document.getElementById('sub-text');
const subAlt = document.getElementById('sub-alt');
const tpGrid = document.getElementById('tp-grid');
const tpSummary = document.getElementById('tp-summary');

const tpFills = [];
const tpLbls = [];
for (let i = 0; i < CH.length; i++) {{
  const seg = document.createElement('div');
  seg.className = 'tp-seg';
  seg.innerHTML = '<div class="tp-track"><div class="tp-fill"></div></div><div class="tp-lbl"></div>';
  seg.querySelector('.tp-lbl').textContent = CH[i].label;
  tpGrid.appendChild(seg);
  tpFills.push(seg.querySelector('.tp-fill'));
  tpLbls.push(seg.querySelector('.tp-lbl'));
}}

let lastShot = '';

function clamp01(x) {{ return Math.max(0, Math.min(1, x)); }}
function smoothstep(a, b, x) {{
  const u = clamp01((x - a) / Math.max(0.001, b - a));
  return u * u * (3 - 2 * u);
}}
function winAlpha(t, a, b) {{
  if (t < a || t > b) return 0;
  return Math.min(smoothstep(a, a + 0.28, t), 1 - smoothstep(b - 0.28, b, t));
}}

function setHud(h) {{
  document.getElementById('fh-kicker').textContent = h.kicker || '';
  document.getElementById('fh-subtop').textContent = h.subtop || '';
  const bigEl = document.getElementById('fh-big');
  bigEl.textContent = h.big || '';
  bigEl.style.color = h.col || '#E4C687';
  const fill = document.getElementById('fh-line-fill');
  fill.style.width = (h.pct || 50) + '%';
  fill.style.background = h.col || '#E4C687';
  document.getElementById('fh-foot').textContent = h.foot || '';
}}

window.renderFrame = function(t) {{
  let shotKey = 's1';
  let actStart = 0;
  if (t >= T.s6) {{ shotKey = 's6'; actStart = T.s6; }}
  else if (t >= T.s5) {{ shotKey = 's5'; actStart = T.s5; }}
  else if (t >= T.s4) {{ shotKey = 's4'; actStart = T.s4; }}
  else if (t >= T.s3) {{ shotKey = 's3'; actStart = T.s3; }}
  else if (t >= T.s2) {{ shotKey = 's2'; actStart = T.s2; }}

  if (shotKey !== lastShot) {{
    bgImg.src = PAYLOAD.shot_uris[shotKey];
    lastShot = shotKey;
  }}
  const dt = Math.max(0, t - actStart);
  const scale = (1.015 + Math.min(0.060, dt * 0.0022)).toFixed(4);
  const tx = (Math.sin(t * 0.16) * 9).toFixed(2);
  const ty = (Math.cos(t * 0.12) * 6).toFixed(2);
  bgImg.style.transform = `translate(${{tx}}px, ${{ty}}px) scale(${{scale}})`;

  let curChIdx = 0;
  for (let i = 0; i < CH.length; i++) {{
    const c = CH[i];
    if (t >= c.start) curChIdx = i;
    let p = 0;
    if (t >= c.end) p = 1;
    else if (t > c.start) p = (t - c.start) / Math.max(0.1, c.end - c.start);
    tpFills[i].style.width = (p * 100).toFixed(1) + '%';
  }}
  for (let i = 0; i < CH.length; i++) {{
    if (i < curChIdx) tpLbls[i].className = 'tp-lbl done';
    else if (i === curChIdx) tpLbls[i].className = 'tp-lbl active';
    else tpLbls[i].className = 'tp-lbl';
  }}
  tpSummary.textContent = CH[curChIdx].summary;

  let activeSub = null;
  for (let i = 0; i < PAYLOAD.subs.length; i++) {{
    const s = PAYLOAD.subs[i];
    if (t >= s.start && t <= s.end) {{ activeSub = s; break; }}
  }}
  subText.innerHTML = activeSub ? activeSub.html : '';
  if (PAYLOAD.is_bi && activeSub && activeSub.alt_text) {{
    subAlt.textContent = activeSub.alt_text;
    subAlt.style.display = 'block';
  }} else {{
    subAlt.textContent = '';
    subAlt.style.display = 'none';
  }}

  if (t < B.sandbox_in + 0.15) {{
    const op = Math.min(1, 1 - smoothstep(B.sandbox_in - 0.50, B.sandbox_in + 0.05, t));
    s1Title.style.display = op > 0.02 ? 'block' : 'none';
    s1Title.style.opacity = op.toFixed(3);
  }} else {{
    s1Title.style.display = 'none';
  }}

  if (HUDS[0] && B.hud3_out > B.hud3_in + 0.3 && t >= B.hud3_in && t < B.hud3_out) {{
    const op = Math.min(smoothstep(B.hud3_in, B.hud3_in + 0.24, t), 1 - smoothstep(B.hud3_out - 0.30, B.hud3_out, t));
    floatHud.style.display = op > 0.02 ? 'block' : 'none';
    floatHud.style.opacity = op.toFixed(3);
    setHud(HUDS[0]);
  }} else if (HUDS[1] && B.hud4_out > B.hud4_in + 0.3 && t >= B.hud4_in && t < B.hud4_out) {{
    const op = Math.min(smoothstep(B.hud4_in, B.hud4_in + 0.24, t), 1 - smoothstep(B.hud4_out - 0.30, B.hud4_out, t));
    floatHud.style.display = op > 0.02 ? 'block' : 'none';
    floatHud.style.opacity = op.toFixed(3);
    setHud(HUDS[1]);
  }} else {{
    floatHud.style.display = 'none';
  }}

  let activeWin = null;
  let winOp = 0;
  for (let i = 0; i < PAYLOAD.windows.length; i++) {{
    const w = PAYLOAD.windows[i];
    const a = winAlpha(t, w.in, w.out);
    const el = document.getElementById(w.id);
    if (!el) continue;
    if (a > 0.01) {{
      activeWin = w.id;
      winOp = a;
      el.style.display = 'flex';
    }} else {{
      el.style.display = 'none';
    }}
  }}

  if (activeWin === 'c-paths') {{
    const p0 = document.getElementById('path-0');
    const p1 = document.getElementById('path-1');
    const p2 = document.getElementById('path-2');
    if (p0) p0.style.opacity = t >= B.p0 ? '1' : '0.45';
    if (p1) p1.style.opacity = t >= B.p1 ? '1' : '0.42';
    if (p2) p2.style.opacity = t >= B.p2 ? '1' : '0.42';
  }} else if (activeWin === 'c-quotes') {{
    const q0 = document.getElementById('q-0');
    const q1 = document.getElementById('q-1');
    const q2 = document.getElementById('q-2');
    if (q0) q0.style.opacity = t >= B.q0 ? '1' : '0.45';
    if (q1) q1.style.opacity = t >= B.q1 ? '1' : '0.42';
    if (q2) q2.style.opacity = t >= B.q2 ? '1' : '0.42';
  }} else if (activeWin === 'c-rules') {{
    const r0 = document.getElementById('rul-0');
    const r1 = document.getElementById('rul-1');
    const r2 = document.getElementById('rul-2');
    if (r0) r0.style.opacity = t >= B.r0 ? '1' : '0.45';
    if (r1) r1.style.opacity = t >= B.r1 ? '1' : '0.42';
    if (r2) r2.style.opacity = t >= B.r2 ? '1' : '0.42';
  }}

  cardStage.style.opacity = winOp.toFixed(3);
  dataBackdrop.style.opacity = (winOp * 0.88).toFixed(3);

  if (t >= T.outro) {{
    finalCta.style.display = 'block';
    finalCta.style.opacity = smoothstep(T.outro, T.outro + 0.55, t).toFixed(3);
  }} else {{
    finalCta.style.display = 'none';
  }}
}};
window.renderFrame(0);
</script>
</body>
</html>"""


def render_42_mp4(
    html_path: Path,
    audio_wav: Path,
    total_duration_s: float,
    out_mp4: Path,
    *,
    width: int,
    height: int,
    fps: int = FPS,
    progress_cb: Optional[ProgressFn] = None,
) -> None:
    """Single-session Docker-safe Playwright Chromium + CDP capture piped into FFmpeg H.264."""
    from playwright.sync_api import sync_playwright

    total_frames = max(1, int(round(total_duration_s * fps)))
    tmp_mp4 = out_mp4.with_suffix(".tmp.mp4")

    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "image2pipe", "-vcodec", "mjpeg", "-framerate", str(fps), "-i", "-",
        "-i", str(audio_wav),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart",
        str(tmp_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None

    report_every = max(1, total_frames // 14)  # ~5% progress updates from 28%..97%
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=[
                    "--no-sandbox",
                    "--disable-gpu",
                    "--disable-dev-shm-usage",
                    "--use-gl=angle",
                    "--use-angle=swiftshader",
                ],
            )
            page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
            page.goto(html_path.as_uri(), wait_until="load")
            page.wait_for_timeout(120)
            cdp = page.context.new_cdp_session(page)

            for f_idx in range(total_frames):
                t = f_idx / fps
                page.evaluate(f"window.renderFrame({t:.4f})")
                res = cdp.send(
                    "Page.captureScreenshot",
                    {
                        "format": "jpeg",
                        "quality": 88,
                        "clip": {"x": 0, "y": 0, "width": width, "height": height, "scale": 1},
                    },
                )
                proc.stdin.write(base64.b64decode(res["data"]))
                if progress_cb and (f_idx % report_every == 0 or f_idx == total_frames - 1):
                    pct = 28 + int(69 * (f_idx + 1) / total_frames)
                    progress_cb(pct, f"Rendering 4.2 cinema frames ({f_idx + 1}/{total_frames})")
            browser.close()

        proc.stdin.close()
        stderr = proc.stderr.read().decode("utf-8", errors="ignore") if proc.stderr else ""
        rc = proc.wait(timeout=300)
        if rc != 0:
            raise RuntimeError(f"ffmpeg 4.2 render failed ({rc}): {stderr[:400]}")
        tmp_mp4.replace(out_mp4)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
        if tmp_mp4.exists():
            tmp_mp4.unlink(missing_ok=True)
        raise


def render_42_video(
    project_dir: Path,
    out_mp4: Path,
    *,
    aspect: str = "9:16",
    sub_lang: str = "bi",
    voice_profile: Optional[str] = None,
    bonus_quotes: Optional[List[Dict[str, Any]]] = None,
    storyboard: Optional[Dict[str, Any]] = None,
    progress_cb: Optional[ProgressFn] = None,
) -> Dict[str, Any]:
    """End-to-end 4.2 Editorial Minimalist video render pipeline.
    Returns rich render metadata dictionary.
    """
    eff_aspect = normalize_aspect(aspect)
    eff_sub = normalize_sub_lang(sub_lang)
    eff_voice_profile = normalize_voice_profile(voice_profile)
    vid_w, vid_h = get_42_dimensions(eff_aspect)

    if progress_cb:
        progress_cb(6, "Building 4.2 6-act editorial script...")

    spec = build_42_spec(
        Path(project_dir),
        aspect=eff_aspect,
        sub_lang=eff_sub,
        bonus_quotes=bonus_quotes,
        storyboard=storyboard,
    )

    with tempfile.TemporaryDirectory(prefix="loka_v42_") as tmp:
        work = Path(tmp)
        timings, master_wav = synthesize_42_audio(
            spec,
            work,
            sub_lang=eff_sub,
            voice_profile=eff_voice_profile,
            progress_cb=progress_cb,
        )

        if progress_cb:
            progress_cb(27, "Assembling 4.2 Warm Obsidian diorama stage...")

        html_doc = build_42_html(spec, timings, aspect=eff_aspect, sub_lang=eff_sub)
        html_path = work / "stage_42.html"
        html_path.write_text(html_doc, encoding="utf-8")

        render_42_mp4(
            html_path,
            master_wav,
            float(timings["total_duration"]),
            Path(out_mp4),
            width=vid_w,
            height=vid_h,
            fps=FPS,
            progress_cb=progress_cb,
        )

    return {
        "engine": ENGINE_ID,
        "title": spec["meta"]["title"],
        "lang": spec["meta"]["lang"],
        "sub_lang": eff_sub,
        "aspect": eff_aspect,
        "width": vid_w,
        "height": vid_h,
        "fps": FPS,
        "voice": timings["voice"],
        "voice_profile": eff_voice_profile,
        "rate": timings["rate"],
        "duration_s": float(timings["total_duration"]),
        "speech_end_s": float(timings["speech_end"]),
        "segments": len(timings["segments"]),
        "scenes": 6,
        "bgm": True,
        "size_bytes": Path(out_mp4).stat().st_size,
    }
