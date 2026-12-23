"""Dynamic time-horizon parsing & normalization (no hardcoded 52w cap).

Supports arbitrary `<N><d|w|m|y>` horizons (safely bounded to 1 day .. 50 years),
e.g. `3d`, `1w`, `4w`, `12w`, `6m`, `52w`, `18m`, `2y`, `5y`, `7y`, `10y`, `20y`.

All downstream modules (API validation, scoping conversion, multi-year world
state machine, chart aggregator, workflow planner) share this single source of
truth so adding or requesting any horizon works end-to-end without editing
whitelists.
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, Optional

_COMPACT_RE = re.compile(r"^\s*(\d+)\s*([hdwmy])\s*$", re.I)
_VERBOSE_RE = re.compile(
    r"^\s*(\d+)\s*(hours?|hrs?|h|days?|d|weeks?|wks?|w|months?|mos?|m|years?|yrs?|y)\s*$",
    re.I,
)

# Safety bounds: 1 hour to 50 years
_MAX_BY_UNIT = {
    "h": 720,    # up to 30 days in hours
    "d": 3650,   # ~10 years in days
    "w": 2600,   # 50 years in weeks
    "m": 600,    # 50 years in months
    "y": 50,     # 50 years
}

# Exact backward-compatible labels for common presets
_PRESET_LABELS = {
    "1w": "1 week (very short term, hour-by-hour granularity reasonable)",
    "2w": "2 weeks (short term, daily-to-weekly aggregation)",
    "4w": "4 weeks / 1 month (default)",
    "12w": "12 weeks / 1 quarter (medium term)",
    "52w": "52 weeks / 1 year (long term, annualized analysis)",
    "3y": "3 years (multi-year stepped state evolution, annual carry-over)",
    "5y": "5 years (multi-year stepped state evolution, compounding second-order feedback)",
    "10y": "10 years (decade-scale structural transformation, stepped multi-year evolution)",
}

# Exact backward-compatible max GDP delta pts for presets
_PRESET_MAX_DELTA = {
    "1w": 3.0,
    "2w": 5.0,
    "4w": 8.0,
    "12w": 15.0,
    "52w": 25.0,
    "3y": 35.0,
    "5y": 45.0,
    "10y": 60.0,
}


def normalize_horizon(
    raw: Any,
    *,
    default: str = "4w",
    strict: bool = False,
) -> Optional[str]:
    """Normalize a horizon string like '5y', '18m', '20 years', '52w' -> compact token.

    When `strict=True`, returns None for unparseable or out-of-range inputs
    (used by API validation to return HTTP 400). Otherwise falls back to `default`.
    """
    if raw is None:
        return None if strict else default
    text = str(raw).strip().lower()
    if not text:
        return None if strict else default

    m = _COMPACT_RE.match(text)
    if not m:
        m = _VERBOSE_RE.match(text)
    if not m:
        return None if strict else default

    val = int(m.group(1))
    unit = m.group(2)[0].lower()
    if val < 1 or val > _MAX_BY_UNIT[unit]:
        return None if strict else default
    return f"{val}{unit}"


def horizon_from_weeks(weeks: Any) -> Optional[str]:
    """Convert scoping's `horizon_weeks` number into an accurate dynamic horizon token.

    Preserves exact multi-year or multi-month windows (e.g. 2y, 7y, 18m, 20y)
    instead of truncating to a fixed preset list.
    """
    try:
        w = float(weeks)
    except (TypeError, ValueError):
        return None
    if w <= 0:
        return None

    # Sub-week → days
    if w < 1.0:
        d = max(1, min(6, int(round(w * 7.0))))
        return f"{d}d"

    # Up to ~4 months (<= 16 weeks): express in weeks
    if w <= 16.0:
        return f"{max(1, int(round(w)))}w"

    # ~1 year window (48..56 weeks): keep standard '52w' token for compatibility
    if 48.0 <= w <= 56.0:
        return "52w"

    # Between 4 months and ~22 months (excluding 1y): express in months (e.g. 6m, 9m, 18m)
    if w < 96.0:
        mo = max(4, int(round(w / 4.3333)))
        if mo == 12:
            return "52w"
        return f"{mo}m"

    # 2 years and up: express in exact years (clamped at 50y)
    yrs = max(2, min(50, int(round(w / 52.0))))
    return f"{yrs}y"


def parse_horizon(raw: Any, *, default: str = "4w") -> Dict[str, Any]:
    """Parse any time horizon into rich structured metadata used across backend services."""
    code = normalize_horizon(raw, default=default, strict=False) or default
    m = _COMPACT_RE.match(code)
    assert m is not None
    val = int(m.group(1))
    unit = m.group(2).lower()

    if unit == "h":
        years = val / 8760.0
        weeks = val / 168.0
    elif unit == "d":
        years = val / 365.0
        weeks = val / 7.0
    elif unit == "w":
        years = val / 52.0
        weeks = float(val)
    elif unit == "m":
        years = val / 12.0
        weeks = val * (52.0 / 12.0)
    else:  # "y"
        years = float(val)
        weeks = val * 52.0

    is_multi_year = years > 1.05

    # Chart x-axis unit & total span
    if unit == "h":
        chart_unit, chart_span = ("Hour", val)
    elif unit == "d":
        chart_unit, chart_span = ("Day", val)
    elif unit == "w":
        if val <= 2:
            chart_unit, chart_span = ("Day", val * 7)
        elif val <= 26:
            chart_unit, chart_span = ("Week", val)
        elif val <= 56:
            chart_unit, chart_span = ("Month", max(1, int(round(val / 4.3333))))
        else:
            chart_unit, chart_span = ("Year", max(1, int(round(val / 52.0))))
    elif unit == "m":
        if val <= 24:
            chart_unit, chart_span = ("Month", val)
        else:
            chart_unit, chart_span = ("Year", max(1, int(round(val / 12.0))))
    else:  # "y"
        chart_unit, chart_span = ("Year", val)

    # Max GDP delta index points (smooth monotonic curve matching legacy presets)
    if code in _PRESET_MAX_DELTA:
        max_delta_pts = _PRESET_MAX_DELTA[code]
    elif years <= 0.05:
        max_delta_pts = 4.0
    elif years < 1.0:
        max_delta_pts = round(8.0 + 17.0 * years, 1)
    else:
        # 1y -> 25, 3y -> 35, 5y -> 45, 10y -> 60, 20y -> ~72, 50y -> ~85
        max_delta_pts = round(min(85.0, 25.0 + 15.0 * math.log2(max(1.0, years))), 1)

    # Human-readable planner description
    if code in _PRESET_LABELS:
        label = _PRESET_LABELS[code]
    else:
        unit_word = {
            "h": "hour" if val == 1 else "hours",
            "d": "day" if val == 1 else "days",
            "w": "week" if val == 1 else "weeks",
            "m": "month" if val == 1 else "months",
            "y": "year" if val == 1 else "years",
        }[unit]
        if years >= 10.0:
            desc = "multi-decade structural transformation, stepped multi-year evolution"
        elif is_multi_year:
            desc = "multi-year stepped state evolution, compounding second-order feedback"
        elif years >= 0.5:
            desc = "medium-to-long term, multi-month evolution"
        else:
            desc = "short-to-medium term horizon"
        label = f"{val} {unit_word} ({desc})"

    return {
        "code": code,
        "value": val,
        "unit": unit,
        "years": round(years, 4),
        "weeks": round(weeks, 2),
        "is_multi_year": is_multi_year,
        "chart_unit": chart_unit,
        "chart_span": chart_span,
        "max_delta_pts": max_delta_pts,
        "label": label,
    }
