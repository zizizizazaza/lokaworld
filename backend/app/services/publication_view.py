"""Read-only publication views. Never rewrite historical run artifacts."""

import re


_OUTCOME = re.compile(
    r"胜率|成功率|达标概率|转正概率|正现金流概率|存活率|生存率|留存率|通过率|转化率|"
    r"\b(?:win[- ]?rate|probability|chance of success|(?:survival|retention|pass|conversion) rate)\b",
    re.I,
)
_DELTA = re.compile(r"变动|变化|增幅|涨跌|降幅|下降|上升|提高|降低|同比|环比|relative|change|shift|delta|decline|drop|increase|decrease|falls?", re.I)
_PERCENT = re.compile(r"^\s*([+\-−]?\s*\d+(?:\.\d+)?)\s*[%％]\s*$")
_WARNINGS = {
    "zh": "这份历史报告混用了概率和变化幅度。原文保留供核对，请重新推演后再引用结果。",
    "en": "This archived report mixes a probability with a change. Review the original and rerun before quoting results.",
}


def _invalid_probability(pack):
    if not isinstance(pack, dict):
        return False
    match = _PERCENT.fullmatch(str(pack.get("stat", "")))
    if not match or 0 <= float("".join(match[1].replace("−", "-").split())) <= 100:
        return False
    def mapping(item):
        return item if isinstance(item, dict) else {}
    summary = mapping(mapping(pack.get("report6")).get("sec1_summary"))
    assumptions = mapping(summary.get("assumptions"))
    for value in (assumptions.get("target"), assumptions.get("metric"),
                  mapping(pack.get("slots")).get("metric"), pack.get("title")):
        label = str(value or "")
        if _OUTCOME.search(label) and not _DELTA.search(label):
            return True
    return False


def publication_view(verdict):
    """Suppress invalid probability headlines without changing genuine negative deltas."""
    if not verdict or (verdict.get("content_version") or 0) >= 3 or verdict.get("historical_warning"):
        return verdict
    if not any(_invalid_probability(p) for p in (verdict, verdict.get("zh"), verdict.get("en"))):
        return verdict
    metric = dict(kind="probability", status="insufficient", unit="%", horizon="",
                  reason_zh=_WARNINGS["zh"], reason_en=_WARNINGS["en"],
                  label_zh="历史结果待核验", label_en="Archived estimate")

    def archived(pack, lang):
        warning = _WARNINGS[lang]
        title = str(pack.get("title") or "")
        if str(pack.get("stat") or "") in title or re.search(r"[-−]\s*\d+(?:\.\d+)?\s*[%％]", title):
            title = metric["label_" + lang]
        return {**pack, "metric": metric, "historical_warning": warning,
                "title": title, "insight": warning, "sub": warning,
                "stat": "待验证" if lang == "zh" else "Unrated",
                "neg": False, "tone": "muted", "bars": [], "compare": None,
                "article": None, "quotes": [], "copy": {}, "scenes": []}

    result = archived(verdict, "zh")
    for lang in ("zh", "en"):
        if isinstance(verdict.get(lang), dict):
            result[lang] = archived(verdict[lang], lang)
    return result


def project_view(verdict):
    """Include copy-ready Markdown in the detail response, never in the plaza list."""
    view = publication_view(verdict)
    if not view or (view.get("content_version") or 0) < 3:
        return view
    from .verdict_extractor import render_v2_report_markdown
    return {**view, **{
        lang: {**view[lang], "report_markdown": render_v2_report_markdown(view, lang=lang)}
        for lang in ("zh", "en") if isinstance(view.get(lang), dict)
    }}
