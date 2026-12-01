"""
report_lint.py — mechanical checks on a finished personal-decision report.

Tests on numbers and structure kept passing while the page itself was wrong:
tables too wide for the report panel, "worst/best" swapped on lower-is-better
measures, literal ** on screen, sections with no body. This module checks
what the reader actually gets — the markdown AND the HTML the shared renderer
(data_adapter.md_body_to_html) turns it into.

    issues = lint_report(markdown, model=None, lang="zh")
    # → [{"code": "table_too_wide", "section": "2. …", "msg": "…"}, …]

No LLM, no network. Used by the tests, by scripts/lint_personal_reports.py
(re-renders every saved case with the current code) and by the report node,
which logs what it finds.
"""

from __future__ import annotations

import html as _html
import json
import math
import re
from typing import Any, Dict, List, Optional

# The report panel is ~620px wide on a desktop; past this many columns the
# cells wrap to one or two characters per line or the table scrolls sideways.
MAX_TABLE_COLS = 6
# Chart category labels the renderer can show without overlapping neighbours.
MAX_CATEGORY_CHARS = 12
SUPPORTED_EXHIBITS = {"comparison", "range_bars", "scenario_range", "grouped_bars", "waterfall", "timeseries"}

_EXHIBIT_RE = re.compile(r"\[\[exhibit\]\]\s*(\{.*?\})\s*\[\[/exhibit\]\]", re.S)
_SECTION_RE = re.compile(r"^## +(.+)$", re.M)
# only where a VALUE should be — a whole table cell, next to a unit, after a
# currency sign — so English prose ("an undefined role", "None of them") passes
_BAD_TOKEN = r"(None|nan|NaN|-?inf|undefined|null)"
_BAD_VALUE_RE = re.compile(
    r"\|\s*" + _BAD_TOKEN + r"\s*(?=\|)"
    r"|" + _BAD_TOKEN + r"\s*(?:万|元|%|/10|个月|年|months?\b|years?\b)"
    r"|[$¥€£]\s*" + _BAD_TOKEN + r"(?![A-Za-z])"
    r"|(?<![A-Za-z])" + _BAD_TOKEN + r"\s*[–-]\s*\d"
    r"|\d\s*[–-]\s*" + _BAD_TOKEN + r"(?![A-Za-z])")
_RAW_HTML_RE = re.compile(r"</?(br|div|span|p|b|i|sup|sub|table|tr|td)\b[^>]*>", re.I)
_TEMPLATE_RE = re.compile(r"\{[a-z_][a-z0-9_]*\}")
_TEXT_CHARS_RE = re.compile(r"[一-鿿A-Za-z0-9]")


def _issue(code: str, section: str, msg: str) -> Dict[str, str]:
    return {"code": code, "section": section, "msg": msg}


def _sections(md: str) -> List[Dict[str, str]]:
    heads = list(_SECTION_RE.finditer(md))
    out = []
    for i, m in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(md)
        out.append({"title": m.group(1).strip(), "body": md[m.end():end]})
    return out


def _cells(row: str) -> List[str]:
    row = row.strip()
    if row.startswith("|"):
        row = row[1:]
    if row.endswith("|"):
        row = row[:-1]
    return [c.strip() for c in row.split("|")]


def _tables(body: str) -> List[List[List[str]]]:
    tables, cur = [], []
    for line in body.splitlines():
        if line.strip().startswith("|"):
            cur.append(line)
        elif cur:
            tables.append(cur)
            cur = []
    if cur:
        tables.append(cur)
    out = []
    for t in tables:
        rows = [_cells(r) for r in t if not re.fullmatch(r"\s*\|?[\s:|-]+\|?\s*", r)]
        if rows:
            out.append(rows)
    return out


def _num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _check_exhibit(spec: Dict[str, Any], sec: str, lower_titles: set) -> List[Dict[str, str]]:
    out = []
    t = spec.get("type")
    title = spec.get("title") or t
    if t not in SUPPORTED_EXHIBITS:
        return [_issue("exhibit_type", sec, f"chart type {t!r} is not one the frontend draws")]
    if t in ("grouped_bars", "timeseries"):
        cats = spec.get("categories") or []
        series = spec.get("series") or []
        if not series:
            out.append(_issue("exhibit_empty", sec, f"chart '{title}' has no series"))
        for s in series:
            data = s.get("data") or []
            if cats and len(data) != len(cats):
                out.append(_issue("exhibit_shape", sec, f"chart '{title}': series '{s.get('name')}' has "
                                                        f"{len(data)} values for {len(cats)} categories"))
            if not all(_num(v) for v in data):
                out.append(_issue("exhibit_value", sec, f"chart '{title}': series '{s.get('name')}' has a "
                                                        f"missing or non-numeric value"))
        if t == "grouped_bars":
            for c in cats:
                if len(str(c)) > MAX_CATEGORY_CHARS:
                    out.append(_issue("chart_label_long", sec, f"chart '{title}': label '{c}' is "
                                                               f"{len(str(c))} chars, labels will collide"))
            names = {s.get("name"): s.get("data") or [] for s in series}
            worst = names.get("差的 10%") or names.get("Worst 10%")
            best = names.get("好的 10%") or names.get("Best 10%")
            if worst and best and all(_num(v) for v in worst + best):
                lower = title in lower_titles
                wrong = [i for i, (w, b) in enumerate(zip(worst, best)) if (w < b if lower else w > b)]
                if wrong:
                    out.append(_issue("tail_direction", sec, f"chart '{title}': 'worst 10%' is better than "
                                                             f"'best 10%' for {len(wrong)} option(s)"))
        if t == "grouped_bars" and len(series) >= 3:
            pass  # colours are the renderer's job (inline-charts.js ramps 3+ series)
    else:
        for s in spec.get("series") or []:
            if "value" in s and not _num(s.get("value")):
                out.append(_issue("exhibit_value", sec, f"chart '{title}': '{s.get('label')}' has no number"))
        if not spec.get("series"):
            out.append(_issue("exhibit_empty", sec, f"chart '{title}' has no series"))
    return out


def _visible_text(html_body: str) -> str:
    s = re.sub(r"<div class=\"inline-exhibit\"[^>]*>.*?</div>", " ", html_body, flags=re.S)
    s = re.sub(r"<[^>]+>", " ", s)
    return _html.unescape(s)


def _prose(md_body: str) -> str:
    return _EXHIBIT_RE.sub(" ", md_body)


def lint_report(md: str, model: Optional[Dict[str, Any]] = None, lang: str = "zh",
                render: bool = True, renderer=None) -> List[Dict[str, str]]:
    """Every problem a reader would see. Empty list = clean."""
    issues: List[Dict[str, str]] = []
    if not (md or "").strip():
        return [_issue("empty_report", "", "the report is empty")]
    secs = _sections(md)
    if not secs:
        issues.append(_issue("no_sections", "", "no '## ' sections"))

    # ── numbering: 1..N with no gaps ──
    nums = [int(m.group(1)) for s in secs for m in [re.match(r"(\d+)\.", s["title"])] if m]
    if nums and nums != list(range(1, len(nums) + 1)):
        issues.append(_issue("numbering", "", f"section numbers run {nums}"))

    lower_titles = set()
    ids = []
    if model:
        try:
            from .report_v2 import Fmt, dlabel
        except ImportError:  # standalone
            from report_v2 import Fmt, dlabel  # type: ignore
        f = Fmt(lang, model.get("currency") or "USD")
        lower_titles = {dlabel(d, f) for d in model.get("dimensions") or [] if d.get("better") == "lower"}
        ids = [pid for pid, p in (model.get("params") or {}).items()
               if "_" in pid and pid != (p.get("label") or pid)]

    md_body_to_html = renderer
    if render and renderer is None:
        try:
            from ..data_adapter import md_body_to_html  # type: ignore
        except Exception:  # noqa: BLE001 — standalone scripts load it themselves
            try:
                from app.services.data_adapter import md_body_to_html  # type: ignore
            except Exception:  # noqa: BLE001
                md_body_to_html = None

    for s in secs:
        name, body = s["title"], s["body"]
        prose = _prose(body)
        if not _TEXT_CHARS_RE.search(prose) and not _EXHIBIT_RE.search(body):
            issues.append(_issue("empty_section", name, "section has no content"))
            continue

        # ── tables ──
        for t in _tables(body):
            width = len(t[0])
            if width > MAX_TABLE_COLS:
                issues.append(_issue("table_too_wide", name, f"table has {width} columns "
                                                              f"(max {MAX_TABLE_COLS}): {' | '.join(t[0])[:80]}"))
            ragged = [i for i, r in enumerate(t[1:], 1) if len(r) != width]
            if ragged:
                issues.append(_issue("table_ragged", name, f"{len(ragged)} row(s) do not have {width} cells"))
            empty = sum(1 for r in t[1:] for c in r if not c)
            if empty:
                issues.append(_issue("table_empty_cell", name, f"{empty} empty cell(s) — write '—'"))

        # ── text that should never reach a reader ──
        for m in _BAD_VALUE_RE.finditer(prose):
            ctx = prose[max(0, m.start() - 20): m.end() + 20].replace("\n", " ")
            tok = next(g for g in m.groups() if g)
            issues.append(_issue("bad_value", name, f"'{tok}' in text: …{ctx}…"))
        for m in _RAW_HTML_RE.finditer(prose):
            issues.append(_issue("raw_html", name, f"raw HTML {m.group(0)!r} — the renderer escapes it"))
        for m in _TEMPLATE_RE.finditer(prose):
            issues.append(_issue("template_left", name, f"unfilled placeholder {m.group(0)}"))
        if lang == "en":
            # Chinese punctuation next to English text: a template that wrote
            # "Net worth（weight 4）：" into English reports
            m = re.search(r"[A-Za-z0-9][（）：；「」]|[（）：；「」][A-Za-z0-9 ]", prose)
            if m:
                ctx = prose[max(0, m.start() - 20): m.end() + 20].replace("\n", " ")
                issues.append(_issue("mixed_punctuation", name, f"Chinese punctuation in English text: …{ctx}…"))
        for pid in ids:
            if re.search(rf"(?<![A-Za-z0-9_]){re.escape(pid)}(?![A-Za-z0-9_])", prose):
                issues.append(_issue("id_leak", name, f"internal id '{pid}' shown to the reader"))

        # ── charts ──
        for m in _EXHIBIT_RE.finditer(body):
            try:
                spec = json.loads(m.group(1))
            except ValueError:
                issues.append(_issue("exhibit_json", name, "chart JSON does not parse (chart silently dropped)"))
                continue
            issues += _check_exhibit(spec, name, lower_titles)

        # ── what the renderer actually shows ──
        if md_body_to_html:
            out = md_body_to_html(body, strip_bilingual_quotes=False)
            vis = _visible_text(out)
            if "**" in vis or re.search(r"(?<!\*)\*(?!\*)\S[^*\n]{0,40}\*", vis):
                issues.append(_issue("literal_markup", name, "asterisks shown as text"))
            if "[[" in vis or "]]" in vis:
                issues.append(_issue("literal_markup", name, "[[…]] marker shown as text"))
            src_n = len(_TEXT_CHARS_RE.findall(re.sub(r"\[[^\]]*\]\([^)]*\)", "x", prose)))
            out_n = len(_TEXT_CHARS_RE.findall(vis))
            if src_n and out_n < src_n * 0.97:
                issues.append(_issue("text_dropped", name, f"renderer dropped text: {src_n} → {out_n} characters"))
            n_ex = len(_EXHIBIT_RE.findall(body))
            n_out = out.count('class="inline-exhibit"')
            if n_out < n_ex:
                issues.append(_issue("exhibit_dropped", name, f"{n_ex} chart(s) in markdown, {n_out} rendered"))
    return issues


def summary(issues: List[Dict[str, str]]) -> str:
    if not issues:
        return "clean"
    by: Dict[str, int] = {}
    for i in issues:
        by[i["code"]] = by.get(i["code"], 0) + 1
    return ", ".join(f"{k}×{v}" for k, v in sorted(by.items()))
