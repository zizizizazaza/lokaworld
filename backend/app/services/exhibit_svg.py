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
import math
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


# Mean glyph advance as a fraction of the font size, for Inter Tight at the
# sizes used here. Same constant the legend packer already assumed inline
# (6.2px at 11.5px ≈ 0.54); named here because the wrapper needs it too.
_CHAR_W = 0.54


def _wrap_lines(text: Any, width: float, size: float, max_lines: int) -> List[str]:
    """Greedy word wrap against an estimated glyph advance.

    SVG <text> does not wrap — it draws one run on one line, however wide. Every
    axis label here is model-written prose ("Import Leakage Adjustment (~40–60%)"),
    so without this each label overran its slot and printed through its
    neighbours into a single illegible line. The browser renderer solves the same
    problem with echarts' `overflow:'break'`; this is that, done by hand.

    A single word wider than the line is kept whole rather than split
    mid-token, matching `break` semantics. A label that needs more than
    `max_lines` is cut with an ellipsis so a clipped label doesn't read as a
    complete one.
    """
    words = str(text or "").split()
    if not words:
        return []
    per = max(4, int(width / (size * _CHAR_W)))   # characters that fit on a line
    lines: List[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if len(cand) <= per or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1][:max(1, per - 1)].rstrip() + "…"
    return lines


def _wrap_text(x: float, y: float, text: Any, *, width: float, size: float = 10.5,
               line_h: float = 12.5, max_lines: int = 3, fill: str = INK,
               weight: int = 400, anchor: str = "middle") -> tuple:
    """Multi-line _text. Returns (svg, consumed_height).

    One <text> per line with an explicit y, rather than <tspan dy=...> — both
    render in WeasyPrint, but explicit y needs no baseline bookkeeping and
    survives being reordered in the body list.
    """
    lines = _wrap_lines(text, width, size, max_lines)
    if not lines:
        return "", 0.0
    out = [_text(x, y + i * line_h, ln, size=size, fill=fill,
                 weight=weight, anchor=anchor) for i, ln in enumerate(lines)]
    return "".join(out), len(lines) * line_h


def _rect(x: float, y: float, w: float, h: float, fill: str, r: float = 2) -> str:
    if w <= 0 or h <= 0:
        return ""
    return (f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" '
            f'rx="{r}" fill="{fill}"/>')


def _nice_ticks(hi: float, target: int = 6) -> List[float]:
    """Axis ticks on round numbers: 0, 2, 4 … rather than 0, 1.9, 3.8 …

    Returns at least [0, step]; the caller scales bars to ticks[-1] so bar ends
    and gridlines share one coordinate system.
    """
    if not (hi > 0) or not math.isfinite(hi):
        return [0.0, 1.0]
    raw = hi / max(target, 1)
    mag = 10.0 ** math.floor(math.log10(raw)) if raw > 0 else 1.0
    step = next((m * mag for m in (1, 2, 2.5, 5, 10) if raw <= m * mag), 10 * mag)
    # Ceil to the next whole step — NOT "while v <= hi". Stopping at the last
    # tick below `hi` leaves the axis shorter than the data (hi=11.4, step=2
    # stops at 10), and the longest bar then runs past the scale it is supposed
    # to be measured against, into the value-label gutter.
    n = max(int(math.ceil(hi / step - 1e-9)), 1)
    return [round(i * step, 10) for i in range(n + 1)]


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

    # Value strings are built up front because the gutter that holds them has to
    # be sized to fit. A fixed 96px gutter assumed a bare number, but `unit` is
    # appended to every row and the model writes real units into it — "8–12 USD
    # billion (6-month estimate)" needs 230px, so the text ran off the right
    # edge of the canvas and the PDF clipped it mid-word.
    VAL_SIZE = 12.0
    if is_range:
        vstr = [f"{_fmt(_num(r.get('lo')))}–{_fmt(_num(r.get('hi')))}{unit}" for r in rows]
    else:
        vstr = [f"{_fmt(_num(r.get('value')))}{unit}" for r in rows]
    widest = max((len(s) for s in vstr), default=0) * VAL_SIZE * _CHAR_W
    # Capped at 40% of the canvas: past that the bars lose the length that makes
    # them comparable, and the label wraps to a second line instead.
    VALUE_W = min(max(96.0, widest + 14.0), W * 0.40)

    LABEL_W = 165.0
    plot_x0, plot_x1 = LABEL_W, W - VALUE_W
    hi_max = max((_num(r.get("hi") if is_range else r.get("value")) for r in rows), default=0) or 1.0
    # Bars are scaled to the last tick, not to hi_max, so a bar end and the
    # gridline beside it mean the same number.
    ticks = _nice_ticks(hi_max)
    axis_max = ticks[-1] or 1.0

    def sx(v: float) -> float:
        return plot_x0 + (plot_x1 - plot_x0) * (v / axis_max)

    # Row labels are model-written and long ("Estimated Leakage (Foreign
    # Operator Repatriation)"). Right-anchored at LABEL_W they used to run off
    # the left edge of the canvas, so they wrap — and the row height grows to
    # hold the tallest label instead of letting neighbouring rows overlap.
    LBL_SIZE, LBL_LINE = 12.0, 13.0
    wrapped = [_wrap_lines(r.get("label"), LABEL_W - 12, LBL_SIZE, 3) for r in rows]
    vwrap = [_wrap_lines(s, VALUE_W - 12, VAL_SIZE, 2) for s in vstr]
    ROW_H = max(34.0,
                max((len(w) for w in wrapped), default=1) * LBL_LINE + 12.0,
                max((len(w) for w in vwrap), default=1) * LBL_LINE + 12.0)
    rows_top, rows_bot = y + 6, y + 10 + len(rows) * ROW_H
    body = [head]
    # Value axis. A floating bar gave the reader nothing to locate its left edge
    # against; zero-based bars need it less, but the ticks are what make the
    # pale range tips comparable from row to row.
    for t in ticks:
        body.append(f'<line x1="{sx(t):.1f}" y1="{rows_top:.1f}" '
                    f'x2="{sx(t):.1f}" y2="{rows_bot:.1f}" '
                    f'stroke="{GRID}" stroke-width="1"/>')
        body.append(_text(sx(t), rows_bot + 14, _fmt(t), size=10, fill=INK,
                          anchor="middle"))
    for i, r in enumerate(rows):
        cy = y + 10 + i * ROW_H + ROW_H / 2
        colour = GOLD if r.get("primary") else FILL_SOFT
        # Vertically centre each wrapped block on the bar it labels.
        ly0 = cy + 4 - (len(wrapped[i]) - 1) * LBL_LINE / 2
        for li, ln in enumerate(wrapped[i]):
            body.append(_text(LABEL_W - 10, ly0 + li * LBL_LINE, ln,
                              size=LBL_SIZE, fill=INK2, anchor="end"))
        if is_range:
            # Length runs 0 → hi, which is the reading people bring to a bar
            # chart, and the solid/pale boundary sits at `lo` so the interval
            # is still legible as the tip. This used to draw ONLY lo → hi, so
            # each bar hung in mid-air and its visible length encoded the RANGE
            # WIDTH rather than the value — a narrow-but-large quantity would be
            # out-drawn by a wide-but-small one. The browser renderer dropped
            # the floating form for exactly this reason; see the `comparison`
            # branch of _exhibitOption in src/components/inline-charts.js.
            lo, hi = _num(r.get("lo")), _num(r.get("hi"))
            pale = "rgba(42,91,215,0.30)" if r.get("primary") else "rgba(42,91,215,0.16)"
            # Pale 0 → hi first, rounded; the solid overlay squares off the left
            # end, leaving one bar with a rounded tip and a crisp step at `lo`.
            body.append(_rect(plot_x0, cy - 8, max(sx(hi) - plot_x0, 2), 16, pale, r=3))
            body.append(_rect(plot_x0, cy - 8, sx(lo) - plot_x0, 16, colour, r=0))
        else:
            v = _num(r.get("value"))
            body.append(_rect(plot_x0, cy - 8, max(sx(v) - plot_x0, 2), 16, colour, r=3))
        vy0 = cy + 4 - (len(vwrap[i]) - 1) * LBL_LINE / 2
        for li, ln in enumerate(vwrap[i]):
            body.append(_text(plot_x1 + 8, vy0 + li * LBL_LINE, ln,
                              size=VAL_SIZE, fill=INK2, weight=600))
    return _svg(rows_bot + 22, "".join(body))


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
    cap_h = 0.0                       # tallest wrapped category caption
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
        cap, ch = _wrap_text(gx + group_w / 2, bot + 15, cat, width=group_w - 10,
                             size=11.5, line_h=13.0, max_lines=3,
                             fill=INK2, weight=600)
        body.append(cap)
        used = ch
        if ci < len(notes) and notes[ci]:
            nt, nh = _wrap_text(gx + group_w / 2, bot + 15 + ch + 3, notes[ci],
                                width=group_w - 10, size=10, line_h=12.0,
                                max_lines=2, fill=INK)
            body.append(nt)
            used += nh + 3
        cap_h = max(cap_h, used)
    return _svg(bot + 10 + cap_h, "".join(body))


# ── waterfall ───────────────────────────────────────────────────────────────
def _waterfall(spec: dict) -> str:
    """Plain columns from zero — deliberately NOT a floating waterfall.

    This mirrors the browser renderer, which abandoned the stacked version (see
    the `t === 'waterfall'` branch in src/components/inline-charts.js). This
    module was a straight port of the code that branch replaced, so it kept
    reproducing all three of the faults that motivated the change:

      * A step carrying `value` but no `delta`, and not flagged `isTotal`, fell
        to d = 0. Its column had zero height and simply did not appear, leaving
        N category labels under N-1 bars — which makes EVERY label look shifted
        one slot to the right rather than reading as one missing bar.
      * A bar that starts partway up has no zero line to read against, and this
        chart hides its value axis.
      * The running total means one bad step silently displaces every step
        after it.

    Columns from zero fix all three: each bar is its own number, negatives drop
    below the axis on their own, `delta` falls back to `value` instead of
    vanishing, and no bar depends on the one before it. The arithmetic story is
    carried by the signed labels (+3.2, -3.5) and the distinct colour on the
    total, which is what a reader was using anyway.
    """
    steps = spec.get("series") or []
    if not steps:
        return ""
    head, y = _head(spec)

    def step_val(s: dict) -> float:
        """One number per step, whichever field the model actually filled."""
        v = s.get("delta")
        return _num(s.get("value") if v is None else v)

    vals = [step_val(s) for s in steps]
    # Zero is always in range: the axis has to be on the canvas for the columns
    # to be read against it, even when every step happens to be positive.
    hi, lo = max(vals + [0.0]), min(vals + [0.0])
    span = (hi - lo) or 1.0

    PLOT_H = 190.0
    top = y + 22                      # room for the label above the tallest column
    bot = top + PLOT_H
    zero = bot - PLOT_H * ((0.0 - lo) / span)

    body = [head, _gridlines(0, W, top, bot)]
    body.append(f'<line x1="0" y1="{zero:.1f}" x2="{W}" y2="{zero:.1f}" '
                f'stroke="rgba(28,37,48,0.28)" stroke-width="1"/>')

    slot = W / max(len(steps), 1)
    bw = min(slot * 0.5, 48.0)
    cap_h = 0.0
    for i, s in enumerate(steps):
        v = vals[i]
        cx = i * slot + slot / 2
        h = PLOT_H * (abs(v) / span)
        yb = (zero - h) if v >= 0 else zero
        colour = GOLD if s.get("isTotal") else (NEG if v < 0 else "rgba(42,91,215,0.5)")
        body.append(_rect(cx - bw / 2, yb, bw, max(h, 1.5), colour, r=2))
        # "Outside" means away from zero in BOTH directions — above a positive
        # column, below a negative one. Anchoring to the bar top instead would
        # print a negative bar's label on the zero line, over the axis.
        ly = (yb - 6) if v >= 0 else (yb + h + 12)
        txt = _fmt(v) if s.get("isTotal") else (f"+{_fmt(v)}" if v > 0 else _fmt(v))
        body.append(_text(cx, ly, txt, size=10.5, fill=INK2, weight=600, anchor="middle"))
        cap, ch = _wrap_text(cx, bot + 15, s.get("label"), width=slot - 8,
                             size=10.5, line_h=12.5, max_lines=3, fill=INK)
        body.append(cap)
        cap_h = max(cap_h, ch)
    return _svg(bot + 10 + cap_h, "".join(body))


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
    # Each line is labelled at its right-hand end with "<name> <last value>".
    # RIGHT was a fixed 118px, but series names are sentences ("Vietnam-
    # Philippines combined inflows (monthly net)"), so the label overran the
    # canvas and the PDF clipped it. Size the gutter to the widest label, capped
    # so the plot keeps most of the width, and wrap what still doesn't fit.
    NAME_SIZE = 11.5
    endlab = [f"{s.get('name') or ''} {int(round(_num((s.get('data') or [0])[-1])))}"
              for s in series if (s.get("data") or [])]
    widest = max((len(s) for s in endlab), default=0) * NAME_SIZE * _CHAR_W
    PLOT_H = 190.0
    RIGHT = min(max(118.0, widest + 16.0), W * 0.34)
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
        lab = f"{s.get('name') or ''} {int(round(_num(s.get('data', [0])[-1])))}"
        lines = _wrap_lines(lab, RIGHT - 12, NAME_SIZE, 3)
        ly0 = pts[-1][1] + 4 - (len(lines) - 1) * 12.5 / 2
        for li, ln in enumerate(lines):
            body.append(_text(pts[-1][0] + 8, ly0 + li * 12.5, ln,
                              size=NAME_SIZE, fill=colour, weight=700 if lead else 600))
    cap_h = 0.0
    slot = x1 / max(len(cats), 1)
    for i, c in enumerate(cats):
        if len(cats) <= 12 or i % max(1, len(cats) // 8) == 0:
            # The first tick sits at x=0 and the last at the plot's right edge,
            # so centring their labels hangs half of each off the canvas. Align
            # the end ticks inward; everything between stays centred.
            anchor = "start" if i == 0 else ("end" if i == len(cats) - 1 else "middle")
            cap, ch = _wrap_text(px(i), bot + 15, c, width=slot - 6, anchor=anchor,
                                 size=10.5, line_h=12.0, max_lines=2, fill=INK)
            body.append(cap)
            cap_h = max(cap_h, ch)
    return _svg(bot + 10 + cap_h, "".join(body))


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
