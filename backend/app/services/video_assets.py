"""
video_assets.py — Editorial visual asset pipeline for LokaWorld explainer videos.

Inspired by wallstreet-explainer's multi-tier visual sourcing & prop cutout workflow:
  1. Curated editorial color palettes (dark & light magazine themes)
  2. Real photography sourcing with local project caching:
       Pexels API (optional) -> Unsplash API (optional) -> Wikimedia Commons (free, zero-key)
  3. AI 3D editorial prop generation on uniform flat #E9E9EE backdrop + automatic
     border flood-fill & feathered alpha cutout (Pillow + NumPy, no heavy ONNX needed)
  4. Report & Discussion evidence extraction ([[exhibit]] charts + real agent quotes)
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import logging
import os
import re
from collections import deque
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

import requests

logger = logging.getLogger(__name__)

# ────────────────────────────────────────────────────── Editorial Palettes ──

PALETTES: Dict[str, Dict[str, Any]] = {
    "editorial_paper": {
        "id": "editorial_paper",
        "name_zh": "杂志纸感",
        "name_en": "Editorial Paper",
        "mode": "light",
        "bg": "#F4EFE6",
        "bg_grad": "radial-gradient(900px 520px at 80% 15%, rgba(200, 62, 43, 0.08), transparent 65%), linear-gradient(180deg, #F7F3EB 0%, #EFE8DC 100%)",
        "surface": "rgba(255, 255, 255, 0.82)",
        "surface_strong": "#FFFFFF",
        "border": "rgba(24, 23, 21, 0.14)",
        "text": "#181715",
        "text_muted": "rgba(24, 23, 21, 0.66)",
        "accent": "#C83E2B",
        "accent_soft": "rgba(200, 62, 43, 0.12)",
        "accent_glow": "rgba(200, 62, 43, 0.30)",
        "highlight_bg": "#FFE169",
        "highlight_text": "#181715",
        "chart_colors": ["#C83E2B", "#1F4E79", "#2E7D5B", "#D98E26", "#6D4C7D"],
        "caption_bg": "rgba(24, 23, 21, 0.86)",
        "caption_text": "#FAF7F2",
        "scrim": "rgba(244, 239, 230, 0.82)",
        "swatch": ["#F4EFE6", "#C83E2B"],
    },
    "obsidian_gold": {
        "id": "obsidian_gold",
        "name_zh": "黑金纪录",
        "name_en": "Obsidian Gold",
        "mode": "dark",
        "bg": "#0B0A09",
        "bg_grad": "radial-gradient(760px 440px at 50% 48%, rgba(245, 176, 65, 0.13), transparent 68%), linear-gradient(180deg, #0D0C0B 0%, #151311 48%, #090807 100%)",
        "surface": "rgba(255, 255, 255, 0.06)",
        "surface_strong": "rgba(18, 20, 26, 0.84)",
        "border": "rgba(255, 255, 255, 0.14)",
        "text": "#FFFFFF",
        "text_muted": "rgba(255, 255, 255, 0.72)",
        "accent": "#EAB454",
        "accent_soft": "rgba(234, 180, 84, 0.14)",
        "accent_glow": "rgba(234, 180, 84, 0.42)",
        "highlight_bg": "rgba(234, 180, 84, 0.34)",
        "highlight_text": "#FFF8E7",
        "chart_colors": ["#EAB454", "#F06458", "#60A5FA", "#34D399", "#C4B5FD"],
        "caption_bg": "rgba(10, 10, 13, 0.0)",
        "caption_text": "#FFFFFF",
        "scrim": "rgba(10, 10, 13, 0.76)",
        "swatch": ["#0A0A0D", "#EAB454"],
    },
    "slate_teal": {
        "id": "slate_teal",
        "name_zh": "科技青灰",
        "name_en": "Slate Teal",
        "mode": "dark",
        "bg": "#0B1217",
        "bg_grad": "radial-gradient(820px 460px at 78% 24%, rgba(45, 212, 191, 0.13), transparent 66%), linear-gradient(180deg, #0B1217 0%, #101C24 55%, #080E13 100%)",
        "surface": "rgba(241, 245, 249, 0.06)",
        "surface_strong": "rgba(15, 26, 34, 0.92)",
        "border": "rgba(226, 232, 240, 0.15)",
        "text": "#F1F5F9",
        "text_muted": "rgba(226, 232, 240, 0.70)",
        "accent": "#2DD4BF",
        "accent_soft": "rgba(45, 212, 191, 0.14)",
        "accent_glow": "rgba(45, 212, 191, 0.38)",
        "highlight_bg": "rgba(45, 212, 191, 0.30)",
        "highlight_text": "#ECFEFF",
        "chart_colors": ["#2DD4BF", "#FBBF24", "#60A5FA", "#FB7185", "#A78BFA"],
        "caption_bg": "rgba(8, 14, 19, 0.76)",
        "caption_text": "#F8FAFC",
        "scrim": "rgba(11, 18, 23, 0.78)",
        "swatch": ["#0E1820", "#2DD4BF"],
    },
    "forest_ledger": {
        "id": "forest_ledger",
        "name_zh": "财报墨绿",
        "name_en": "Forest Ledger",
        "mode": "dark",
        "bg": "#0A1511",
        "bg_grad": "radial-gradient(760px 440px at 22% 22%, rgba(212, 175, 55, 0.12), transparent 65%), linear-gradient(180deg, #0A1511 0%, #10221B 52%, #07100D 100%)",
        "surface": "rgba(244, 241, 234, 0.06)",
        "surface_strong": "rgba(14, 30, 24, 0.92)",
        "border": "rgba(244, 241, 234, 0.15)",
        "text": "#F4F1EA",
        "text_muted": "rgba(244, 241, 234, 0.70)",
        "accent": "#E5B94E",
        "accent_soft": "rgba(229, 185, 78, 0.14)",
        "accent_glow": "rgba(229, 185, 78, 0.38)",
        "highlight_bg": "rgba(229, 185, 78, 0.32)",
        "highlight_text": "#FFFBEB",
        "chart_colors": ["#E5B94E", "#34D399", "#60A5FA", "#F87171", "#FDBA74"],
        "caption_bg": "rgba(7, 16, 13, 0.78)",
        "caption_text": "#FAF7F0",
        "scrim": "rgba(10, 21, 17, 0.80)",
        "swatch": ["#0D1F18", "#E5B94E"],
    },
    "cobalt_brief": {
        "id": "cobalt_brief",
        "name_zh": "策略钴蓝",
        "name_en": "Cobalt Brief",
        "mode": "dark",
        "bg": "#0A1020",
        "bg_grad": "radial-gradient(820px 460px at 72% 28%, rgba(96, 165, 250, 0.15), transparent 66%), linear-gradient(180deg, #0A1020 0%, #111C36 52%, #070C18 100%)",
        "surface": "rgba(241, 245, 249, 0.06)",
        "surface_strong": "rgba(14, 24, 48, 0.92)",
        "border": "rgba(191, 219, 254, 0.16)",
        "text": "#F8FAFC",
        "text_muted": "rgba(226, 232, 240, 0.72)",
        "accent": "#60A5FA",
        "accent_soft": "rgba(96, 165, 250, 0.15)",
        "accent_glow": "rgba(96, 165, 250, 0.40)",
        "highlight_bg": "rgba(251, 191, 36, 0.32)",
        "highlight_text": "#FEFCE8",
        "chart_colors": ["#60A5FA", "#FBBF24", "#34D399", "#F472B6", "#A78BFA"],
        "caption_bg": "rgba(7, 12, 24, 0.78)",
        "caption_text": "#FFFFFF",
        "scrim": "rgba(10, 16, 32, 0.80)",
        "swatch": ["#0D1730", "#60A5FA"],
    },
}

DEFAULT_THEME = "editorial_paper"


def pick_default_theme(title: str, report_md: str = "") -> str:
    """Auto-select a fitting editorial palette from the report domain."""
    blob = f"{title} {report_md[:1200]}".lower()
    if any(k in blob for k in ("调研", "受访", "实验", "对照", "survey", "experiment", "a/b")):
        return "editorial_paper"
    if any(k in blob for k in ("房", "房价", "学区", "楼市", "拍卖", "利率", "经济", "市场", "real estate", "market", "housing", "auction")):
        return "forest_ledger"
    if any(k in blob for k in ("博弈", "价格战", "补贴", "竞争", "策略", "game", "pricing war", "subsidy", "competitor")):
        return "cobalt_brief"
    if any(k in blob for k in ("传播", "社交", "爆款", "kol", "ai", "智能", "科技", "订阅", "saas", "network", "viral", "software")):
        return "slate_teal"
    return "obsidian_gold"


def get_palette(theme_id: Optional[str]) -> Dict[str, Any]:
    return PALETTES.get(str(theme_id or "").strip().lower(), PALETTES[DEFAULT_THEME])


# ────────────────────────────────────────── Report & Discussion Context ──

_EXHIBIT_RE = re.compile(r"\[\[exhibit\]\]\s*(\{.*?\})\s*\[\[/exhibit\]\]", re.S)


def extract_discussion_quotes(project_dir: Path, limit: int = 8) -> List[Dict[str, str]]:
    """Pull real virtual-agent / respondent quotes from project artifacts."""
    quotes: List[Dict[str, str]] = []
    seen: set[str] = set()

    def _add(speaker: str, role: str, text: str, source: str = ""):
        clean = re.sub(r"\s+", " ", str(text or "")).strip().strip('“”"\'')
        if len(clean) < 12 or len(clean) > 220:
            return
        key = clean[:40]
        if key in seen:
            return
        seen.add(key)
        quotes.append({
            "speaker": str(speaker or "虚拟受访者").strip()[:28],
            "role": str(role or "").strip()[:36],
            "quote": clean[:160],
            "source": str(source or "模拟访谈").strip()[:24],
        })

    # 1. Personal / Survey / Sandbox / Experiment JSON
    for fname in ("05b_personal_v2.json", "05b_personal_result.json"):
        p = project_dir / fname
        if not p.exists():
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        # Survey / Experiment / Sandbox posts
        for key in ("posts", "discussion", "transcript", "rounds"):
            items = data.get(key)
            if not isinstance(items, list):
                continue
            for it in items:
                if not isinstance(it, dict):
                    continue
                content = it.get("content") or it.get("text") or it.get("quote") or it.get("rationale") or ""
                speaker = it.get("author") or it.get("name") or it.get("actor") or it.get("speaker") or ""
                role = it.get("persona") or it.get("segment") or it.get("group") or it.get("role") or ""
                _add(speaker, role, content, "模拟讨论")
                if len(quotes) >= limit:
                    return quotes
        # Nested scenario_record / survey_result
        for nested_k in ("survey_result", "sandbox_result", "experiment_result", "result"):
            sub = data.get(nested_k)
            if not isinstance(sub, dict):
                continue
            for r in (sub.get("responses") or sub.get("respondents") or [])[:40]:
                if not isinstance(r, dict):
                    continue
                q = r.get("quote") or r.get("comment") or r.get("reason") or ""
                _add(r.get("name") or r.get("id") or "受访者", r.get("segment") or r.get("persona") or "", q, "虚拟调研")
                if len(quotes) >= limit:
                    return quotes

    # 2. OASIS social simulation posts (if economic/social mode)
    oasis_p = project_dir / "05_oasis_sim.json"
    if oasis_p.exists() and len(quotes) < limit:
        try:
            odata = json.loads(oasis_p.read_text(encoding="utf-8"))
            for it in (odata.get("posts") or odata.get("feed") or [])[:30]:
                if isinstance(it, dict):
                    _add(it.get("author") or it.get("username") or "模拟主体",
                         it.get("role") or it.get("group") or "",
                         it.get("content") or it.get("text") or "",
                         "社区模拟")
                    if len(quotes) >= limit:
                        return quotes
        except Exception:
            pass

    # 3. Fallback: blockquotes inside 05c_report.md
    rep_p = project_dir / "05c_report.md"
    if rep_p.exists() and len(quotes) < limit:
        try:
            md = rep_p.read_text(encoding="utf-8")
            for m in re.finditer(r"^[>]\s*(.+)$", md, re.M):
                line = re.sub(r"[*_`]", "", m.group(1)).strip()
                if len(line) >= 16:
                    _add("报告原话", "核心摘录", line, "模拟报告")
                    if len(quotes) >= limit:
                        break
        except Exception:
            pass

    return quotes[:limit]


def normalize_exhibit_for_video(ex: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Convert an [[exhibit]] JSON block from 05c_report.md into a clean video chart spec."""
    if not isinstance(ex, dict):
        return None
    title = str(ex.get("title") or ex.get("caption") or "").strip()[:48]
    unit = str(ex.get("unit") or "").strip()[:16]
    ctype = str(ex.get("type") or ex.get("chart") or "bar").strip().lower()

    # Format A: bars / horizontal_bar / grouped_bar with items [{label, value}] or labels + values
    bars: List[Dict[str, Any]] = []
    if isinstance(ex.get("bars"), list):
        for b in ex["bars"][:7]:
            if isinstance(b, dict) and b.get("label") is not None:
                try:
                    bars.append({
                        "label": str(b["label"])[:18],
                        "value": float(b.get("value", 0)),
                        "display": str(b.get("display") or ""),
                    })
                except Exception:
                    pass
    elif isinstance(ex.get("labels"), list) and isinstance(ex.get("values"), list):
        for lbl, val in list(zip(ex["labels"], ex["values"]))[:7]:
            try:
                bars.append({"label": str(lbl)[:18], "value": float(val), "display": ""})
            except Exception:
                pass
    elif isinstance(ex.get("data"), list) and ex["data"] and isinstance(ex["data"][0], dict):
        for row in ex["data"][:7]:
            lbl = row.get("label") or row.get("name") or row.get("x") or row.get("option") or ""
            val = row.get("value") if row.get("value") is not None else (row.get("y") if row.get("y") is not None else row.get("score"))
            if lbl and val is not None:
                try:
                    bars.append({"label": str(lbl)[:18], "value": float(val), "display": ""})
                except Exception:
                    pass

    if len(bars) >= 2:
        return {
            "kind": "hbar" if len(bars) >= 5 else "bar",
            "title": title,
            "unit": unit,
            "bars": bars,
        }

    # Format B: timeseries / line with x/labels + series [{name, values}]
    x_labels = ex.get("x") or ex.get("labels") or ex.get("rounds") or []
    series_raw = ex.get("series") or ex.get("lines") or []
    if isinstance(series_raw, list) and series_raw:
        series: List[Dict[str, Any]] = []
        for s in series_raw[:4]:
            if not isinstance(s, dict):
                continue
            vals = s.get("values") or s.get("data") or []
            if isinstance(vals, list) and len(vals) >= 2:
                try:
                    fvals = [float(v) for v in vals[:12]]
                    series.append({
                        "name": str(s.get("name") or s.get("label") or f"Series {len(series)+1}")[:18],
                        "values": fvals,
                    })
                except Exception:
                    pass
        if series:
            n = len(series[0]["values"])
            xs = [str(x)[:10] for x in (x_labels[:n] if isinstance(x_labels, list) and len(x_labels) >= n else [f"R{i+1}" for i in range(n)])]
            return {
                "kind": "line",
                "title": title,
                "unit": unit,
                "x": xs,
                "series": series,
            }

    return None


# ────────────────────────────────────────── Stock Photo Sourcing (Tier 1) ──

_UA = "LokaWorldVideoBot/2.0 (https://lokaworld.vercel.app)"


def _image_bytes_to_data_uri(raw: bytes, *, max_w: int = 1280, fmt: str = "JPEG") -> Optional[str]:
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(raw))
        if fmt.upper() == "JPEG":
            if im.mode not in ("RGB", "L"):
                im = im.convert("RGB")
            if im.width > max_w:
                h = max(1, int(im.height * (max_w / im.width)))
                im = im.resize((max_w, h), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=86, optimize=True)
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            return f"data:image/jpeg;base64,{b64}"
        else:
            im = im.convert("RGBA")
            if im.width > max_w:
                h = max(1, int(im.height * (max_w / im.width)))
                im = im.resize((max_w, h), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, format="PNG", optimize=True)
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            return f"data:image/png;base64,{b64}"
    except Exception as e:
        logger.debug(f"video_assets: image encode failed: {e}")
        return None


def _fetch_pexels(query: str, api_key: str) -> Optional[Tuple[bytes, str]]:
    try:
        r = requests.get(
            "https://api.pexels.com/v1/search",
            params={"query": query, "per_page": 4, "orientation": "landscape"},
            headers={"Authorization": api_key, "User-Agent": _UA},
            timeout=10,
        )
        if r.status_code != 200:
            return None
        photos = r.json().get("photos") or []
        for ph in photos:
            src = (ph.get("src") or {}).get("large2x") or (ph.get("src") or {}).get("large")
            if not src:
                continue
            img_r = requests.get(src, headers={"User-Agent": _UA}, timeout=12)
            if img_r.status_code == 200 and len(img_r.content) > 5000:
                credit = f"Pexels · {ph.get('photographer') or 'Photo'}"
                return img_r.content, credit
    except Exception as e:
        logger.debug(f"video_assets: pexels failed for {query!r}: {e}")
    return None


def _fetch_unsplash(query: str, access_key: str) -> Optional[Tuple[bytes, str]]:
    try:
        r = requests.get(
            "https://api.unsplash.com/search/photos",
            params={"query": query, "per_page": 4, "orientation": "landscape"},
            headers={"Authorization": f"Client-ID {access_key}", "User-Agent": _UA},
            timeout=10,
        )
        if r.status_code != 200:
            return None
        results = r.json().get("results") or []
        for ph in results:
            url = (ph.get("urls") or {}).get("regular")
            if not url:
                continue
            img_r = requests.get(url, headers={"User-Agent": _UA}, timeout=12)
            if img_r.status_code == 200 and len(img_r.content) > 5000:
                author = (ph.get("user") or {}).get("name") or "Photo"
                return img_r.content, f"Unsplash · {author}"
    except Exception as e:
        logger.debug(f"video_assets: unsplash failed for {query!r}: {e}")
    return None


def _fetch_pixabay(query: str, api_key: str) -> Optional[Tuple[bytes, str]]:
    """High-quota free photography backup via Pixabay API (100 req/min)."""
    try:
        r = requests.get(
            "https://pixabay.com/api/",
            params={
                "key": api_key,
                "q": query,
                "image_type": "photo",
                "orientation": "horizontal",
                "safesearch": "true",
                "per_page": 5,
            },
            headers={"User-Agent": _UA},
            timeout=10,
        )
        if r.status_code != 200:
            return None
        hits = r.json().get("hits") or []
        for ph in hits:
            url = ph.get("largeImageURL") or ph.get("webformatURL")
            if not url:
                continue
            img_r = requests.get(url, headers={"User-Agent": _UA}, timeout=12)
            if img_r.status_code == 200 and len(img_r.content) > 6000:
                author = ph.get("user") or "Photo"
                return img_r.content, f"Pixabay · {author}"
    except Exception as e:
        logger.debug(f"video_assets: pixabay failed for {query!r}: {e}")
    return None


def _fetch_wikimedia(query: str) -> Optional[Tuple[bytes, str]]:
    """Zero-key free photography fallback via Wikimedia Commons MediaWiki API."""
    try:
        r = requests.get(
            "https://commons.wikimedia.org/w/api.php",
            params={
                "action": "query",
                "generator": "search",
                "gsrnamespace": "6",
                "gsrsearch": f"{query} filetype:bitmap",
                "gsrlimit": "8",
                "prop": "imageinfo",
                "iiprop": "url|size|mime",
                "iiurlwidth": "1280",
                "format": "json",
            },
            headers={"User-Agent": _UA},
            timeout=10,
        )
        if r.status_code != 200:
            return None
        pages = (r.json().get("query") or {}).get("pages") or {}
        candidates: List[Tuple[float, str, str]] = []
        skip_words = (
            "logo", "icon", "flag", "map", "chart", "diagram", "coat_of_arms", "seal", "signature",
            "engraving", "etching", "woodcut", "lithograph", "drawing", "sketch", "painting",
            "illustration", "poster", "medieval", "18th", "19th", "17th", "antique", "manuscript",
        )
        for page in pages.values():
            title = str(page.get("title") or "")
            low = title.lower()
            if any(w in low for w in skip_words):
                continue
            infos = page.get("imageinfo") or []
            if not infos:
                continue
            info = infos[0]
            mime = str(info.get("mime") or "")
            if mime not in ("image/jpeg", "image/png", "image/webp"):
                continue
            w = int(info.get("width") or 0)
            h = int(info.get("height") or 0)
            if w < 640 or h < 360:
                continue
            aspect = w / max(1, h)
            # Prefer landscape editorial photos (1.2 .. 2.1)
            score = 10.0 - abs(aspect - 1.55) * 4.0 + min(3.0, w / 1000.0)
            if aspect < 1.0:
                score -= 5.0
            thumb = info.get("thumburl") or info.get("url")
            if thumb:
                candidates.append((score, thumb, "Wikimedia Commons"))
        candidates.sort(key=lambda x: x[0], reverse=True)
        for _, url, credit in candidates[:3]:
            img_r = requests.get(url, headers={"User-Agent": _UA}, timeout=12)
            if img_r.status_code == 200 and len(img_r.content) > 8000:
                return img_r.content, credit
    except Exception as e:
        logger.debug(f"video_assets: wikimedia failed for {query!r}: {e}")
    return None


def _fetch_wikipedia_pageimage(query: str) -> Optional[Tuple[bytes, str]]:
    """Zero-key curated hero photography via Wikipedia pageimages API."""
    try:
        r = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "generator": "search",
                "gsrsearch": query,
                "gsrlimit": "6",
                "prop": "pageimages",
                "pithumbsize": "1280",
                "format": "json",
            },
            headers={"User-Agent": _UA},
            timeout=10,
        )
        if r.status_code != 200:
            return None
        pages = (r.json().get("query") or {}).get("pages") or {}
        candidates: List[Tuple[float, str, str]] = []
        skip = (
            ".svg", "logo", "icon", "flag", "map", "diagram", "chart",
            "engraving", "etching", "woodcut", "lithograph", "drawing", "painting", "sketch",
        )
        for page in pages.values():
            thumb = page.get("thumbnail") or {}
            src = str(thumb.get("source") or "")
            if not src or any(s in src.lower() for s in skip):
                continue
            w = int(thumb.get("width") or 0)
            h = int(thumb.get("height") or 0)
            if w < 500 or h < 320:
                continue
            aspect = w / max(1, h)
            if aspect < 1.0:
                continue
            score = 10.0 - abs(aspect - 1.5) * 3.0 + min(3.0, w / 1000.0)
            title = str(page.get("title") or "Wikipedia").strip()[:28]
            candidates.append((score, src, f"Wiki · {title}"))
        candidates.sort(key=lambda x: x[0], reverse=True)
        for _, url, credit in candidates[:3]:
            img_r = requests.get(url, headers={"User-Agent": _UA}, timeout=12)
            if img_r.status_code == 200 and len(img_r.content) > 8000:
                return img_r.content, credit
    except Exception as e:
        logger.debug(f"video_assets: wikipedia pageimage failed for {query!r}: {e}")
    return None


def _fetch_openverse(query: str) -> Optional[Tuple[bytes, str]]:
    """Zero-key free photography via Openverse (Flickr / WordPress / CC photos)."""
    try:
        r = requests.get(
            "https://api.openverse.org/v1/images/",
            params={
                "q": query,
                "aspect_ratio": "wide",
                "category": "photograph",
                "page_size": 6,
            },
            headers={"User-Agent": _UA},
            timeout=10,
        )
        if r.status_code != 200:
            return None
        results = r.json().get("results") or []
        for item in results:
            w = int(item.get("width") or 0)
            h = int(item.get("height") or 0)
            if w and h and (w < 640 or h < 360 or (w / max(1, h)) < 1.05):
                continue
            url = item.get("url") or item.get("thumbnail")
            if not url:
                continue
            try:
                img_r = requests.get(url, headers={"User-Agent": _UA}, timeout=12)
                ctype = (img_r.headers.get("content-type") or "").lower()
                if img_r.status_code == 200 and len(img_r.content) > 8000 and ("image" in ctype or url.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))):
                    creator = str(item.get("creator") or item.get("source") or "Openverse").strip()[:28]
                    return img_r.content, f"CC Photo · {creator}"
            except Exception:
                continue
    except Exception as e:
        logger.debug(f"video_assets: openverse failed for {query!r}: {e}")
    return None


def _query_variants(query: str) -> List[str]:
    """Build progressively broader search queries so 4-5 word prompts still hit real photos."""
    words = [w for w in re.findall(r"[A-Za-z0-9]+", query) if len(w) >= 2]
    if not words:
        return [query.strip()] if query.strip() else []
    variants: List[str] = []
    def _push(v: str):
        v = v.strip()
        if v and v.lower() not in {x.lower() for x in variants}:
            variants.append(v)
    _push(" ".join(words))
    if len(words) > 2:
        _push(" ".join(words[:2]))
        _push(" ".join(words[-2:]))
    if len(words) > 1:
        _push(words[0])
    return variants


def fetch_stock_photo(query: str, cache_dir: Path) -> Optional[Dict[str, str]]:
    """Fetch and cache a landscape editorial photo; returns {data_uri, credit} or None."""
    q = re.sub(r"\s+", " ", str(query or "")).strip()
    if not q:
        return None
    cache_dir.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha1(q.lower().encode("utf-8")).hexdigest()[:12]
    jpg_p = cache_dir / f"photo_{h}.jpg"
    meta_p = cache_dir / f"photo_{h}.json"
    if jpg_p.exists() and jpg_p.stat().st_size > 2000:
        credit = "Editorial Photo"
        if meta_p.exists():
            try:
                credit = json.loads(meta_p.read_text(encoding="utf-8")).get("credit") or credit
            except Exception:
                pass
        uri = _image_bytes_to_data_uri(jpg_p.read_bytes(), max_w=1280, fmt="JPEG")
        if uri:
            return {"data_uri": uri, "credit": credit}

    res: Optional[Tuple[bytes, str]] = None
    pexels_key = os.environ.get("PEXELS_API_KEY", "").strip()
    unsplash_key = os.environ.get("UNSPLASH_ACCESS_KEY", "").strip()
    pixabay_key = os.environ.get("PIXABAY_API_KEY", "").strip()
    variants = _query_variants(q)

    for vq in variants:
        if pexels_key and res is None:
            res = _fetch_pexels(vq, pexels_key)
        if unsplash_key and res is None:
            res = _fetch_unsplash(vq, unsplash_key)
        if pixabay_key and res is None:
            res = _fetch_pixabay(vq, pixabay_key)
        if res is None:
            res = _fetch_openverse(vq)
        if res is None:
            res = _fetch_wikipedia_pageimage(vq)
        if res is None:
            res = _fetch_wikimedia(vq)
        if res is not None:
            break

    if res is None:
        return None

    raw_bytes, credit = res
    uri = _image_bytes_to_data_uri(raw_bytes, max_w=1280, fmt="JPEG")
    if not uri:
        return None
    try:
        b64_part = uri.split(",", 1)[1]
        jpg_p.write_bytes(base64.b64decode(b64_part))
        meta_p.write_text(json.dumps({"query": q, "credit": credit}, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return {"data_uri": uri, "credit": credit}


# ─────────────────────── AI 3D Prop Generation + Flat-BG Cutout (Tier 6) ──

def cut_flat_bg(raw_bytes: bytes, *, low_thresh: float = 20.0, high_thresh: float = 44.0) -> Optional[bytes]:
    """
    Remove uniform flat studio background (#E9E9EE or detected corner color)
    using border flood-fill + feathered anti-aliased alpha, then tight-crop.
    Directly inspired by wallstreet-explainer's gen_prop.sh + cut_img.py,
    implemented in pure Pillow + NumPy so it needs zero ONNX model downloads.
    """
    try:
        import numpy as np
        from PIL import Image
    except ImportError:
        return None

    try:
        im = Image.open(io.BytesIO(raw_bytes)).convert("RGBA")
        # Downscale very large images before flood-fill for speed
        if max(im.width, im.height) > 768:
            scale = 768.0 / max(im.width, im.height)
            im = im.resize((int(im.width * scale), int(im.height * scale)), Image.Resampling.LANCZOS)

        arr = np.array(im, dtype=np.float32)
        h, w, _ = arr.shape
        rgb = arr[:, :, :3]

        # Sample the 4 corners (8x8 patches) to estimate exact flat background RGB
        patch = max(4, min(12, h // 40, w // 40))
        corners = np.concatenate([
            rgb[:patch, :patch].reshape(-1, 3),
            rgb[:patch, -patch:].reshape(-1, 3),
            rgb[-patch:, :patch].reshape(-1, 3),
            rgb[-patch:, -patch:].reshape(-1, 3),
        ], axis=0)
        bg_rgb = np.median(corners, axis=0)

        # Euclidean RGB distance from background
        dist = np.linalg.norm(rgb - bg_rgb[None, None, :], axis=2)

        # Flood-fill from all 4 image edges through pixels within high_thresh
        passable = dist <= high_thresh
        visited = np.zeros((h, w), dtype=bool)
        q: deque[Tuple[int, int]] = deque()

        for x in range(w):
            if passable[0, x]:
                visited[0, x] = True
                q.append((0, x))
            if passable[h - 1, x] and not visited[h - 1, x]:
                visited[h - 1, x] = True
                q.append((h - 1, x))
        for y in range(h):
            if passable[y, 0] and not visited[y, 0]:
                visited[y, 0] = True
                q.append((y, 0))
            if passable[y, w - 1] and not visited[y, w - 1]:
                visited[y, w - 1] = True
                q.append((y, w - 1))

        while q:
            cy, cx = q.popleft()
            if cy > 0 and not visited[cy - 1, cx] and passable[cy - 1, cx]:
                visited[cy - 1, cx] = True
                q.append((cy - 1, cx))
            if cy + 1 < h and not visited[cy + 1, cx] and passable[cy + 1, cx]:
                visited[cy + 1, cx] = True
                q.append((cy + 1, cx))
            if cx > 0 and not visited[cy, cx - 1] and passable[cy, cx - 1]:
                visited[cy, cx - 1] = True
                q.append((cy, cx - 1))
            if cx + 1 < w and not visited[cy, cx + 1] and passable[cy, cx + 1]:
                visited[cy, cx + 1] = True
                q.append((cy, cx + 1))

        # Build alpha: interior stays 255; exterior background ramps smoothly from 0..255
        alpha = np.full((h, w), 255.0, dtype=np.float32)
        bg_factor = np.clip((dist - low_thresh) / max(1.0, high_thresh - low_thresh), 0.0, 1.0)
        alpha[visited] = bg_factor[visited] * 255.0

        # Guard: if >96% of pixels became transparent (bad cutout), abort cutout
        if float(np.mean(alpha < 30)) > 0.96:
            return None

        out_arr = arr.copy()
        out_arr[:, :, 3] = np.minimum(out_arr[:, :, 3], alpha)
        out_im = Image.fromarray(out_arr.astype(np.uint8), mode="RGBA")

        # Tight-crop transparent margin with small 10px breathing room
        bbox = out_im.getbbox()
        if bbox:
            pad = 10
            x0 = max(0, bbox[0] - pad)
            y0 = max(0, bbox[1] - pad)
            x1 = min(w, bbox[2] + pad)
            y1 = min(h, bbox[3] + pad)
            out_im = out_im.crop((x0, y0, x1, y1))

        buf = io.BytesIO()
        out_im.save(buf, format="PNG", optimize=True)
        return buf.getvalue()
    except Exception as e:
        logger.debug(f"video_assets: cut_flat_bg failed: {e}")
        return None


def _get_image_gen_config() -> Optional[Tuple[str, str, str]]:
    """Return (api_key, base_url, model) if an image generation provider is configured."""
    key = (
        os.environ.get("VIDEO_IMAGE_API_KEY")
        or os.environ.get("OPENAI_IMAGE_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
        or ""
    ).strip()
    if not key:
        return None
    base_url = (os.environ.get("VIDEO_IMAGE_BASE_URL") or "https://api.openai.com/v1").strip().rstrip("/")
    model = (os.environ.get("VIDEO_IMAGE_MODEL") or "gpt-image-1").strip()
    return key, base_url, model


def _render_procedural_3d_prop(prop_prompt: str, accent_hex: str) -> str:
    """
    Zero-key fallback: synthesize a crisp 2.5D isometric glass/matte editorial
    emblem as an SVG data URI matching the prompt's domain & theme accent color.
    Ensures every `prop_spotlight` / key scene gets a high-craft floating visual
    even when no paid image-generation API key is configured.
    """
    low = (prop_prompt or "").lower()
    ac = accent_hex if re.match(r"^#[0-9a-fA-F]{6}$", accent_hex or "") else "#E5B94E"

    if any(k in low for k in ("tea", "coffee", "cup", "drink", "beverage", "cafe", "茶", "咖啡", "杯")):
        # 2.5D stylized editorial drink cup + lid + straw + floating price ring
        inner = f"""
        <ellipse cx="256" cy="402" rx="116" ry="28" fill="#000" opacity="0.28"/>
        <path d="M168 176 L344 176 L316 376 C312 396 200 396 196 376 Z" fill="url(#gBody)" stroke="rgba(255,255,255,0.35)" stroke-width="3"/>
        <path d="M174 238 L338 238 L328 310 L184 310 Z" fill="{ac}" opacity="0.92"/>
        <ellipse cx="256" cy="176" rx="96" ry="26" fill="url(#gTop)" stroke="rgba(255,255,255,0.55)" stroke-width="3"/>
        <path d="M160 162 C160 130 352 130 352 162 L352 178 C352 198 160 198 160 178 Z" fill="url(#gLid)" stroke="rgba(255,255,255,0.45)" stroke-width="2.5"/>
        <rect x="276" y="72" width="18" height="92" rx="9" transform="rotate(14 285 118)" fill="{ac}" stroke="#FFF" stroke-width="2.5"/>
        <circle cx="256" cy="274" r="24" fill="#FFF" opacity="0.92"/>
        <circle cx="256" cy="274" r="12" fill="{ac}"/>
        """
    elif any(k in low for k in ("house", "home", "building", "estate", "apartment", "房", "楼", "学区")):
        # 2.5D isometric architectural block + glowing roof
        inner = f"""
        <ellipse cx="256" cy="410" rx="146" ry="34" fill="#000" opacity="0.28"/>
        <polygon points="256,118 392,196 256,268 120,196" fill="{ac}" stroke="rgba(255,255,255,0.55)" stroke-width="3"/>
        <polygon points="120,196 256,268 256,396 120,324" fill="url(#gLeft)" stroke="rgba(255,255,255,0.28)" stroke-width="2.5"/>
        <polygon points="392,196 256,268 256,396 392,324" fill="url(#gRight)" stroke="rgba(255,255,255,0.22)" stroke-width="2.5"/>
        <polygon points="158,244 214,274 214,322 158,292" fill="{ac}" opacity="0.88"/>
        <polygon points="296,278 352,248 352,296 296,326" fill="#FFF" opacity="0.24"/>
        """
    elif any(k in low for k in ("coin", "money", "profit", "gold", "price", "bank", "cash", "钱", "利润", "补贴", "币")):
        # 2.5D stacked isometric metallic coins + rising bar
        inner = f"""
        <ellipse cx="256" cy="412" rx="138" ry="30" fill="#000" opacity="0.28"/>
        <path d="M138 320 L138 362 C138 390 374 390 374 362 L374 320 Z" fill="url(#gLeft)" stroke="rgba(255,255,255,0.25)" stroke-width="2.5"/>
        <ellipse cx="256" cy="320" rx="118" ry="36" fill="url(#gTop)" stroke="rgba(255,255,255,0.45)" stroke-width="2.5"/>
        <path d="M148 252 L148 294 C148 320 364 320 364 294 L364 252 Z" fill="{ac}" opacity="0.86" stroke="rgba(255,255,255,0.35)" stroke-width="2.5"/>
        <ellipse cx="256" cy="252" rx="108" ry="32" fill="{ac}" stroke="#FFF" stroke-width="3"/>
        <path d="M162 184 L162 222 C162 246 350 246 350 222 L350 184 Z" fill="url(#gBody)" stroke="rgba(255,255,255,0.38)" stroke-width="2.5"/>
        <ellipse cx="256" cy="184" rx="94" ry="28" fill="url(#gTop)" stroke="#FFF" stroke-width="3"/>
        <ellipse cx="256" cy="184" rx="58" ry="16" fill="none" stroke="{ac}" stroke-width="4"/>
        """
    elif any(k in low for k in ("scale", "balance", "auction", "gavel", "compare", "天平", "拍卖", "博弈")):
        # 2.5D editorial equilibrium prism & orbiting spheres
        inner = f"""
        <ellipse cx="256" cy="410" rx="140" ry="28" fill="#000" opacity="0.28"/>
        <polygon points="256,148 350,368 162,368" fill="url(#gBody)" stroke="rgba(255,255,255,0.38)" stroke-width="3"/>
        <polygon points="256,148 350,368 256,368" fill="url(#gRight)" opacity="0.65"/>
        <rect x="92" y="182" width="328" height="16" rx="8" transform="rotate(-8 256 190)" fill="{ac}" stroke="#FFF" stroke-width="2.5"/>
        <circle cx="122" cy="212" r="40" fill="url(#gTop)" stroke="#FFF" stroke-width="3"/>
        <circle cx="388" cy="168" r="52" fill="{ac}" stroke="#FFF" stroke-width="3"/>
        """
    else:
        # 2.5D isometric data monolith cube + glowing accent core (universal editorial prop)
        inner = f"""
        <ellipse cx="256" cy="416" rx="140" ry="30" fill="#000" opacity="0.28"/>
        <polygon points="256,104 396,184 256,264 116,184" fill="url(#gTop)" stroke="rgba(255,255,255,0.55)" stroke-width="3"/>
        <polygon points="116,184 256,264 256,396 116,316" fill="url(#gLeft)" stroke="rgba(255,255,255,0.28)" stroke-width="2.5"/>
        <polygon points="396,184 256,264 256,396 396,316" fill="url(#gRight)" stroke="rgba(255,255,255,0.22)" stroke-width="2.5"/>
        <polygon points="256,146 336,192 256,238 176,192" fill="{ac}" stroke="#FFF" stroke-width="2.5"/>
        <circle cx="256" cy="192" r="22" fill="#FFF" opacity="0.92"/>
        """

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">'
        f'<defs>'
        f'<radialGradient id="gGlow" cx="50%" cy="45%" r="48%">'
        f'<stop offset="0%" stop-color="{ac}" stop-opacity="0.32"/>'
        f'<stop offset="100%" stop-color="{ac}" stop-opacity="0"/>'
        f'</radialGradient>'
        f'<linearGradient id="gTop" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.96"/>'
        f'<stop offset="100%" stop-color="#CBD5E1" stop-opacity="0.88"/>'
        f'</linearGradient>'
        f'<linearGradient id="gBody" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0%" stop-color="#F8FAFC" stop-opacity="0.94"/>'
        f'<stop offset="100%" stop-color="#94A3B8" stop-opacity="0.92"/>'
        f'</linearGradient>'
        f'<linearGradient id="gLid" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="#FFFFFF"/>'
        f'<stop offset="100%" stop-color="#CBD5E1"/>'
        f'</linearGradient>'
        f'<linearGradient id="gLeft" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="#334155"/>'
        f'<stop offset="100%" stop-color="#0F172A"/>'
        f'</linearGradient>'
        f'<linearGradient id="gRight" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0%" stop-color="#1E293B"/>'
        f'<stop offset="100%" stop-color="#090D16"/>'
        f'</linearGradient>'
        f'</defs>'
        f'<circle cx="256" cy="240" r="210" fill="url(#gGlow)"/>'
        f'{inner}'
        f'</svg>'
    )
    b64 = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{b64}"


def _call_image_gen_api(
    full_prompt: str,
    api_key: str,
    base_url: str,
    model: str,
    size: str = "1024x1024",
) -> Optional[bytes]:
    """
    Call an OpenAI- or SiliconFlow-compatible `/images/generations` endpoint
    and return raw image bytes. Returns None gracefully on 429/timeout/errors.
    """
    is_sf = "siliconflow" in base_url.lower()
    if is_sf:
        payload: Dict[str, Any] = {
            "model": model,
            "prompt": full_prompt,
            "image_size": size,
            "batch_size": 1,
        }
    else:
        payload = {
            "model": model,
            "prompt": full_prompt,
            "size": size,
            "n": 1,
        }
        if "gpt-image" not in model.lower():
            payload["response_format"] = "b64_json"

    try:
        r = requests.post(
            f"{base_url}/images/generations",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=35,
        )
        if r.status_code != 200:
            logger.warning(f"video_assets: image gen HTTP {r.status_code}: {r.text[:200]}")
            return None
        body = r.json()
        items = body.get("images") or body.get("data") or []
        first = items[0] if items else {}
        if first.get("b64_json"):
            return base64.b64decode(first["b64_json"])
        if first.get("url"):
            ir = requests.get(first["url"], timeout=20)
            if ir.status_code == 200 and len(ir.content) > 2000:
                return ir.content
    except Exception as e:
        logger.warning(f"video_assets: image gen request failed: {e}")
    return None


def generate_concept_illustration(
    concept_prompt: str,
    accent_hex: str,
    cache_dir: Path,
) -> Optional[str]:
    """
    Loka World 3.0 Section 5 Rule #3:
    Generate a moody, high-contrast minimalist editorial concept metaphor image
    (strictly NO text, NO numbers, NO watermarks) via SiliconFlow Kolors / OpenAI.
    Cached on disk; returns None gracefully on missing key, 429, or timeout.
    """
    prompt_clean = re.sub(r"\s+", " ", str(concept_prompt or "")).strip()
    if not prompt_clean:
        return None
    cache_dir.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha1(f"concept|{prompt_clean.lower()}|{accent_hex.lower()}".encode("utf-8")).hexdigest()[:12]
    jpg_p = cache_dir / f"concept_{h}.jpg"
    if jpg_p.exists() and jpg_p.stat().st_size > 2000:
        return _image_bytes_to_data_uri(jpg_p.read_bytes(), max_w=1280, fmt="JPEG")

    cfg = _get_image_gen_config()
    if cfg is None:
        return None
    api_key, base_url, model = cfg
    full_prompt = (
        f"Minimalist dark editorial concept art metaphor: {prompt_clean}. "
        f"Deep obsidian charcoal #0A0A0D atmosphere with warm amber gold {accent_hex} rim lighting, "
        f"dramatic chiaroscuro silhouette and architectural depth, Wall Street Journal / Economist documentary aesthetic. "
        f"STRICTLY NO TEXT, NO LETTERS, NO NUMBERS, NO LABELS, NO WATERMARKS, NO UI."
    )
    raw = _call_image_gen_api(full_prompt, api_key, base_url, model, size="1024x1024")
    if not raw:
        return None
    uri = _image_bytes_to_data_uri(raw, max_w=1280, fmt="JPEG")
    if not uri:
        return None
    try:
        jpg_p.write_bytes(base64.b64decode(uri.split(",", 1)[1]))
    except Exception:
        pass
    return uri


def generate_3d_prop(prop_prompt: str, accent_hex: str, cache_dir: Path) -> Optional[str]:
    """
    Generate a single stylized 3D editorial prop on a flat #E9E9EE backdrop,
    cut out the background to transparent PNG, cache it, and return a data URI.
    Falls back cleanly to a high-craft procedural 2.5D isometric editorial emblem
    when no image generation API key is configured or rate-limited.
    """
    prompt_clean = re.sub(r"\s+", " ", str(prop_prompt or "")).strip()
    if not prompt_clean:
        return None

    cache_dir.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha1(f"{prompt_clean.lower()}|{accent_hex.lower()}".encode("utf-8")).hexdigest()[:12]
    png_p = cache_dir / f"prop_{h}.png"
    if png_p.exists() and png_p.stat().st_size > 2000:
        b64 = base64.b64encode(png_p.read_bytes()).decode("ascii")
        return f"data:image/png;base64,{b64}"

    cfg = _get_image_gen_config()
    if cfg is None:
        return _render_procedural_3d_prop(prompt_clean, accent_hex)
    api_key, base_url, model = cfg

    full_prompt = (
        f"A single stylized 3D isometric editorial prop object: {prompt_clean}. "
        f"Tactile matte clay and subtle brushed metal finish, soft studio key lighting, "
        f"accent color {accent_hex}, centered with generous empty margin around the object, "
        f"isolated on a completely uniform flat light-gray #E9E9EE studio background. "
        f"No text, no numbers, no watermark, no background scenery, no frame."
    )

    raw_bytes = _call_image_gen_api(full_prompt, api_key, base_url, model, size="1024x1024")
    if not raw_bytes:
        return _render_procedural_3d_prop(prompt_clean, accent_hex)

    cut_png = cut_flat_bg(raw_bytes)
    if not cut_png:
        uri = _image_bytes_to_data_uri(raw_bytes, max_w=512, fmt="PNG")
        return uri or _render_procedural_3d_prop(prompt_clean, accent_hex)

    try:
        png_p.write_bytes(cut_png)
    except Exception:
        pass
    b64 = base64.b64encode(cut_png).decode("ascii")
    return f"data:image/png;base64,{b64}"


# ────────────────────────────────────────── Storyboard Asset Hydration ──

def hydrate_storyboard_assets(
    storyboard: Dict[str, Any],
    project_dir: Path,
    progress_cb: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    Attach cached data URIs (`_photo_uri`, `_prop_uri`, `_snapshot_uri`, `_concept_uri`)
    onto a copy of the storyboard scenes right before HTML rendering.
    Never mutates the saved 05e_report_script.json with huge base64 strings.
    """
    sb = json.loads(json.dumps(storyboard))
    pal = get_palette(sb.get("theme"))
    cache_dir = project_dir / "_video_assets"
    scenes = sb.get("scenes") or []
    total = max(1, len(scenes))

    # 1. Capture Loka World 3.0 product UI evidence snapshots (Agents / Report / Discussion)
    snapshots: Dict[str, Any] = {}
    try:
        try:
            from .video_snapshots import capture_product_snapshots
        except ImportError:
            from video_snapshots import capture_product_snapshots  # type: ignore[no-redef]
        if progress_cb:
            progress_cb(16, "Capturing Loka World product evidence snapshots...")
        snapshots = capture_product_snapshots(project_dir) or {}
    except Exception as e:
        logger.debug(f"video_assets: product snapshots skipped: {e}")

    if snapshots.get("agent_count"):
        sb["agent_count"] = int(snapshots["agent_count"])

    props_generated = 0
    photos_loaded = 0
    concepts_loaded = 0
    snapshots_attached = 0
    photo_misses: List[str] = []

    for idx, sc in enumerate(scenes):
        if progress_cb:
            pct = 18 + int(8 * (idx + 1) / total)
            progress_cb(pct, f"Sourcing editorial visuals ({idx + 1}/{total})...")

        # Map 3.0 product evidence snapshots onto Agents (idx=1), Report/Burn (idx=3), Voices/Discussion (idx=4)
        snap_tab = str(sc.get("snapshot_tab") or "").strip().lower()
        ch_low = str(sc.get("chapter") or "").strip().lower()
        if not snap_tab:
            if ch_low in ("agents", "受众", "智能体", "样本") or (len(scenes) == 6 and idx == 1):
                snap_tab = "agents"
            elif ch_low in ("burn", "report", "轨迹", "报告", "博弈") or (len(scenes) == 6 and idx == 3):
                snap_tab = "report"
            elif ch_low in ("voices", "discussion", "原声", "原话", "访谈") or sc.get("type") == "evidence" or (len(scenes) == 6 and idx == 4):
                snap_tab = "discussion"
        if snap_tab in ("agents", "report", "discussion") and snapshots.get(snap_tab):
            sc["_snapshot_uri"] = snapshots[snap_tab]
            sc["_snapshot_label"] = f"LIVE LOKA WORLD · {snap_tab.upper()}"
            snapshots_attached += 1

        # Optional AI concept metaphor illustration (at most 2 per video, per 3.0 Section 5)
        concept_p = str(sc.get("concept_prompt") or "").strip()
        if concept_p and concepts_loaded < 2:
            c_uri = generate_concept_illustration(concept_p, pal["accent"], cache_dir)
            if c_uri:
                sc["_concept_uri"] = c_uri
                concepts_loaded += 1

        photo_q = str(sc.get("photo_query") or "").strip()
        if photo_q and photos_loaded < 3 and sc.get("type") in (
            "photo_split", "hero_stat", "arrow", "quote", "prop_spotlight", "compare"
        ):
            ph = fetch_stock_photo(photo_q, cache_dir)
            if ph:
                sc["_photo_uri"] = ph["data_uri"]
                sc["_photo_credit"] = ph["credit"]
                photos_loaded += 1
            else:
                photo_misses.append(photo_q)

        prop_p = str(sc.get("prop_prompt") or "").strip()
        if not prop_p and sc.get("type") == "prop_spotlight":
            prop_p = str(sc.get("headline") or sb.get("title") or "editorial data prism")
        if prop_p and props_generated < 2 and sc.get("type") in ("prop_spotlight", "photo_split", "icon_card", "hero_stat"):
            prop_uri = generate_3d_prop(prop_p, pal["accent"], cache_dir)
            if prop_uri:
                sc["_prop_uri"] = prop_uri
                props_generated += 1

    sb["_assets_summary"] = {
        "snapshots_loaded": snapshots_attached,
        "snapshot_source": snapshots.get("source") or "none",
        "concepts_loaded": concepts_loaded,
        "photos_loaded": photos_loaded,
        "props_loaded": props_generated,
        "photo_misses": photo_misses[:4],
    }
    return sb
