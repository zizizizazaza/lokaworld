"""Render report exhibit specs to inline SVG for the server-side PDF.

WHY THIS EXISTS
---------------
The backend PDF (`/api/project/<id>/report.pdf`, built by report_pdf.py with
WeasyPrint) used to delete every figure before printing. The comment explaining
that said the placeholders "render onto a <canvas> in the browser; in a static
PDF they are just empty boxes" — true of the browser-side charts, but the
conclusion was wrong for exhibits, because the exhibit's ENTIRE dataset is
already sitting in the HTML the generator is holding:

    <div class="inline-exhibit" data-exhibit="{&quot;type&quot;:&quot;grouped_bars&quot;,...}"></div>

So no browser, no headless Chromium and no client-side screenshot upload is
needed. Parse the JSON, emit an SVG, and let WeasyPrint draw it — which it does
natively. The output is vector, so it stays sharp when the PDF is printed or
projected, unlike a rasterised canvas snapshot.

CONTRACT
--------
`exhibit_to_svg(spec)` returns an SVG string, or '' when the spec is a type this
module does not draw yet. The caller treats '' as "fall back to removing the
placeholder", so an unimplemented type degrades to today's behaviour instead of
failing the whole export.

Spec shapes are taken from the frontend renderer (`_exhibitOption` in
src/components/inline-charts.js) rather than guessed — that file is the
authority on what the report generator actually emits, and four separate
frontend guards have already shipped checking field names the producer never
sends. Palette and font are copied from the same file so a figure looks the same
in the PDF as it does on screen.
"""
from __future__ import annotations

import html as _html
import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Palette, lifted verbatim from inline-charts.js ───────────────────────────
GOLD = "#2a5bd7"      # hero series
GOLD2 = "#5b83e3"
NAVY = "#0b2948"      # comparison series
INK = "#54585c"       # secondary text
INK2 = "#1c2530"      # primary text
GREY = "#9aa3ad"
GRID = "rgba(28,37,48,0.08)"
NEG = "#c96b6b"       # negative waterfall step
FILL_SOFT = "rgba(42,91,215,0.42)"
FONT = "Inter Tight, Inter, system-ui, sans-serif"

W = 720               # logical canvas width; the PDF scales it to the text column


def _esc(s: Any) -> str:
    return _html.escape("" if s is None else str(s), quote=True)


def _num(v: Any, default: float = 0.0) -> float:
    try:
        f = float(v)
        return f if f == f and f not in (float("inf"), float("-inf")) else default
    except (TypeError, ValueError):
        return default


def _fmt(v: Any) -> str:
    """Thousands separators, and no trailing .0 on whole numbers — matches the
    frontend's Number.toLocaleString() output closely enough to read as one
    family."""
    f = _num(v)
    return f"{int(round(f)):,}" if abs(f - round(f)) < 1e-9 else f"{f:,.2f}".rstrip("0").rstrip(".")


def _text(x: float, y: float, s: Any, *, size: float = 12, fill: str = INK2,
          weight: int = 400, anchor: str = "start", italic: bool = False) -> str:
    if s is None or str(s) == "":
        return ""
    style = f'font-family:{FONT};font-size:{size}px;font-weight:{weight};fill:{fill}'
    if italic:
        style += ";font-style:italic"
    return (f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" '
            f'style="{style}">{_esc(s)}</text>')


def _rect(x: float, y: float, w: float, h: float, fill: str, r: float = 2) -> str:
    if w <= 0 or h <= 0:
        return ""
    return (f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" '
            f'rx="{r}" fill="{fill}"/>')


def _gridlines(x0: float, x1: float, y0: float, y1: float, n: int = 4) -> str:
    out = []
    for i in range(n + 1):
        y = y0 + (y1 - y0) * i / n
        out.append(f'<line x1="{x0:.1f}" y1="{y:.1f}" x2="{x1:.1f}" y2="{y:.1f}" '
                   f'stroke="{GRID}" stroke-width="1"/>')
    return "".join(out)


def _svg(height: float, body: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {height:.0f}" '
            f'width="100%" style="display:block;max-width:{W}px;height:auto">'
            f'{body}</svg>')


def _legend(series: List[dict], y: float, colour_for) -> str:
    """Swatch + name row. Wraps to a second line rather than running off the
    canvas — scenario legends carry sentences like "High scenario (70%
    infrastructure retention, 15% visitor retention)"."""
    out, x, row = [], 0.0, 0
    for i, s in enumerate(series):
        name = str(s.get("name") or "")
        wpx = 16 + len(name) * 6.2
        if x and x + wpx > W:
            row += 1
            x = 0.0
        yy = y + row * 17
        out.append(_rect(x, yy - 8, 10, 10, colour_for(i), r=2))
        out.append(_text(x + 15, yy, name, size=11.5, fill=INK))
        x += wpx + 14
    return "".join(out), (row + 1) * 17


def _head(spec: dict) -> tuple:
    """Top padding for the plot. Returns (svg, consumed_height) — and the svg is
    deliberately always empty.

    This used to draw the title, subtitle and `delta` inside the figure, on the
    premise stated in its old docstring: that the PDF replaced the whole
    placeholder div, so the SVG had to carry its own heading. That premise is
    stale. `_exhibits_to_svg` (report_pdf.py) now wraps every figure in
    <figure class="exhibit"> with a <figcaption> and an .exhibit-sub paragraph
    built from the same two fields, so the SVG heading printed the title and
    subtitle a SECOND time, directly under the HTML ones.

    `delta` turned that redundancy into visible breakage. It was drawn
    right-anchored on the SAME baseline as the SVG title (x=W, y=14), a layout
    that only survives if delta is a short accent like "+76%". It isn't — the
    model writes whole sentences into the field ("Range width driven by import
    content (40-60% of construction) and labor-income elasticity"), so the text
    ran leftward across the full 720px canvas and printed straight through the
    title. The browser renderer hit the identical collision and resolved it by
    dropping the field rather than tuning the geometry a fourth time (see
    `deltaGraphic` in src/components/inline-charts.js). Same decision here, so
    the two renderers draw the same figure again.

    The small non-zero padding keeps a legend row's ascenders inside the
    viewBox — the legend mounts at y + 12 and its text is ~11.5px.
    """
    return "", 4.0


# ── comparison / range_bars — horizontal bars ───────────────────────────────
def _horizontal_bars(spec: dict) -> str:
    rows = (spec.get("series") or [])[:8]
    if not rows:
        return ""
    head, y = _head(spec)
    is_range = any(r.get("lo") is not None or r.get("hi") is not None for r in rows)
    unit = f" {spec['unit']}" if spec.get("unit") else ""

    LABEL_W, VALUE_W = 165.0, 96.0
    plot_x0, plot_x1 = LABEL_W, W - VALUE_W
    hi_max = max((_num(r.get("hi") if is_range else r.get("value")) for r in rows), default=0) or 1.0

    ROW_H = 34.0
    body = [head]
    for i, r in enumerate(rows):
        cy = y + 10 + i * ROW_H + ROW_H / 2
        colour = GOLD if r.get("primary") else FILL_SOFT
        body.append(_text(LABEL_W - 10, cy + 4, r.get("label"), size=12, fill=INK2, anchor="end"))
        if is_range:
            lo, hi = _num(r.get("lo")), _num(r.get("hi"))
            bx = plot_x0 + (plot_x1 - plot_x0) * (lo / hi_max)
            bw = (plot_x1 - plot_x0) * ((hi - lo) / hi_max)
            body.append(_rect(bx, cy - 8, max(bw, 2), 16, colour, r=3))
            body.append(_text(plot_x1 + 8, cy + 4, f"{_fmt(lo)}–{_fmt(hi)}{unit}",
                              size=12, fill=INK2, weight=600))
        else:
            v = _num(r.get("value"))
            bw = (plot_x1 - plot_x0) * (v / hi_max)
            body.append(_rect(plot_x0, cy - 8, max(bw, 2), 16, colour, r=3))
            body.append(_text(plot_x1 + 8, cy + 4, f"{_fmt(v)}{unit}",
                              size=12, fill=INK2, weight=600))
    return _svg(y + 10 + len(rows) * ROW_H + 8, "".join(body))


# ── grouped_bars / scenario_range — vertical grouped bars ───────────────────
def _vertical_groups(spec: dict, ranged: bool) -> str:
    cats = spec.get("categories") or []
    series = spec.get("series") or []
    if not cats or not series:
        return ""
    head, y = _head(spec)

    def colour_for(si: int) -> str:
        if ranged:
            return GOLD if si == 0 else "#9db8ec"
        if len(series) <= 1:
            return GOLD
        return GOLD if si == 0 else NAVY

    leg, leg_h = ("", 0)
    if len(series) > 1:
        leg, leg_h = _legend(series, y + 12, colour_for)
        y += leg_h + 8

    notes = spec.get("notes") or []
    PLOT_H = 190.0
    top = y + 26                      # room for the value label above the tallest bar
    bot = top + PLOT_H
    ratios = spec.get("ratios") if isinstance(spec.get("ratios"), list) else []

    # Peak drives the scale. Ranged specs carry [lo, hi] pairs and are plotted at
    # the midpoint, exactly as the frontend does, with the range as the label.
    def cell(si: int, ci: int):
        data = series[si].get("data") or []
        if ci >= len(data):
            return None
        d = data[ci]
        if ranged:
            if not isinstance(d, (list, tuple)) or len(d) < 2:
                return None
            lo, hi = _num(d[0]), _num(d[1])
            return {"v": (lo + hi) / 2.0, "label": f"{_fmt(lo)}–{_fmt(hi)}"}
        return {"v": _num(d), "label": _fmt(d)}

    peak = 0.0
    for si in range(len(series)):
        for ci in range(len(cats)):
            c = cell(si, ci)
            if c:
                peak = max(peak, c["v"])
    peak = peak or 1.0

    body = [head, leg, _gridlines(0, W, top, bot)]
    group_w = W / max(len(cats), 1)
    bar_w = min(group_w / (len(series) + 1.4), 46.0)
    for ci, cat in enumerate(cats):
        gx = ci * group_w
        span = bar_w * len(series) + 6 * (len(series) - 1)
        x0 = gx + (group_w - span) / 2
        for si in range(len(series)):
            c = cell(si, ci)
            if not c:
                continue
            h = PLOT_H * (c["v"] / peak)
            bx = x0 + si * (bar_w + 6)
            body.append(_rect(bx, bot - h, bar_w, h, colour_for(si), r=2))
            body.append(_text(bx + bar_w / 2, bot - h - 6, c["label"],
                              size=10.5, fill=INK2, weight=600, anchor="middle"))
        if ci < len(ratios) and ratios[ci] not in (None, ""):
            body.append(_text(gx + group_w / 2, top - 8, ratios[ci],
                              size=20, fill=INK2, weight=700, anchor="middle"))
        body.append(_text(gx + group_w / 2, bot + 15, cat,
                          size=11.5, fill=INK2, weight=600, anchor="middle"))
        if ci < len(notes) and notes[ci]:
            body.append(_text(gx + group_w / 2, bot + 28, notes[ci],
                              size=10, fill=INK, anchor="middle"))
    return _svg(bot + (34 if notes else 22), "".join(body))


# ── waterfall ───────────────────────────────────────────────────────────────
def _waterfall(spec: dict) -> str:
    steps = spec.get("series") or []
    if not steps:
        return ""
    head, y = _head(spec)
    run, bars = 0.0, []
    for s in steps:
        if s.get("isTotal"):
            v = _num(s.get("value"), run)
            bars.append({"base": 0.0, "h": abs(v), "label": _fmt(v),
                         "colour": GOLD, "cat": s.get("label")})
        else:
            d = _num(s.get("delta"))
            if d >= 0:
                bars.append({"base": run, "h": d, "label": f"+{_fmt(d)}",
                             "colour": "rgba(42,91,215,0.5)", "cat": s.get("label")})
                run += d
            else:
                run += d
                bars.append({"base": run, "h": -d, "label": _fmt(d),
                             "colour": NEG, "cat": s.get("label")})
    peak = max((b["base"] + b["h"] for b in bars), default=1.0) or 1.0
    PLOT_H = 190.0
    top, bot = y + 26, y + 26 + PLOT_H
    body = [head, _gridlines(0, W, top, bot)]
    slot = W / max(len(bars), 1)
    bw = min(slot * 0.5, 48.0)
    for i, b in enumerate(bars):
        cx = i * slot + slot / 2
        h = PLOT_H * (b["h"] / peak)
        yb = bot - PLOT_H * ((b["base"] + b["h"]) / peak)
        body.append(_rect(cx - bw / 2, yb, bw, max(h, 1.5), b["colour"], r=2))
        body.append(_text(cx, yb - 6, b["label"], size=10.5, fill=INK2,
                          weight=600, anchor="middle"))
        body.append(_text(cx, bot + 15, b["cat"], size=10.5, fill=INK, anchor="middle"))
    return _svg(bot + 24, "".join(body))


# ── timeseries ──────────────────────────────────────────────────────────────
def _timeseries(spec: dict) -> str:
    series = spec.get("series") or []
    if not series:
        return ""
    head, y = _head(spec)
    cats = spec.get("categories") or [f"T{i + 1}" for i in range(len(series[0].get("data") or []))]
    if not cats:
        return ""
    vals = [_num(v) for s in series for v in (s.get("data") or [])]
    if not vals:
        return ""
    lo, hi = min(vals), max(vals)
    if hi - lo < 1e-9:
        hi, lo = hi + 1, lo - 1
    PLOT_H, RIGHT = 190.0, 118.0
    top, bot = y + 16, y + 16 + PLOT_H
    x1 = W - RIGHT
    body = [head, _gridlines(0, x1, top, bot)]

    def px(i: int) -> float:
        return (x1 * i / (len(cats) - 1)) if len(cats) > 1 else x1 / 2

    def py(v: float) -> float:
        return bot - PLOT_H * ((v - lo) / (hi - lo))

    for si, s in enumerate(series):
        lead = bool(s.get("lead")) or si == 0
        colour = GOLD if lead else GREY
        pts = [(px(i), py(_num(v))) for i, v in enumerate(s.get("data") or [])]
        if not pts:
            continue
        d = " ".join(f"{'M' if i == 0 else 'L'}{x:.1f},{yy:.1f}" for i, (x, yy) in enumerate(pts))
        dash = "" if lead else ' stroke-dasharray="5 4"'
        if lead:
            area = d + f" L{pts[-1][0]:.1f},{bot:.1f} L{pts[0][0]:.1f},{bot:.1f} Z"
            body.append(f'<path d="{area}" fill="rgba(42,91,215,0.08)"/>')
        body.append(f'<path d="{d}" fill="none" stroke="{colour}" '
                    f'stroke-width="{3 if lead else 1.8}"{dash}/>')
        body.append(_text(pts[-1][0] + 8, pts[-1][1] + 4,
                          f"{s.get('name') or ''} {int(round(_num(s.get('data', [0])[-1])))}",
                          size=11.5, fill=colour, weight=700 if lead else 600))
    for i, c in enumerate(cats):
        if len(cats) <= 12 or i % max(1, len(cats) // 8) == 0:
            body.append(_text(px(i), bot + 15, c, size=10.5, fill=INK, anchor="middle"))
    return _svg(bot + 24, "".join(body))


_RENDERERS = {
    "comparison": lambda s: _horizontal_bars(s),
    "range_bars": lambda s: _horizontal_bars(s),
    "grouped_bars": lambda s: _vertical_groups(s, ranged=False),
    "scenario_range": lambda s: _vertical_groups(s, ranged=True),
    "waterfall": _waterfall,
    "timeseries": _timeseries,
}


def exhibit_to_svg(spec: Optional[Dict[str, Any]]) -> str:
    """Spec dict → inline SVG string. '' when the type has no renderer here
    (caller falls back to dropping the placeholder) or when the spec is empty.

    Never raises: a malformed spec must not take the whole PDF down with it.
    """
    if not isinstance(spec, dict):
        return ""
    fn = _RENDERERS.get(str(spec.get("type") or ""))
    if not fn:
        logger.info("exhibit_svg: no server renderer for type=%r", spec.get("type"))
        return ""
    try:
        return fn(spec) or ""
    except Exception:
        logger.exception("exhibit_svg: renderer failed for type=%r", spec.get("type"))
        return ""


SUPPORTED_TYPES = frozenset(_RENDERERS)
