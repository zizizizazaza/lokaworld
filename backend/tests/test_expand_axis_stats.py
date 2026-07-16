"""Axis short-name / bullet counting — preview N must equal emit N."""

import re


def _axis_short_name(axis_line: str) -> str:
    s = str(axis_line or "")
    for sep in (":", "："):
        if sep in s:
            s = s.split(sep, 1)[0]
            break
    return s.strip()


def _count_bullets(text: str) -> int:
    return len(re.findall(r"^\s*[-*•]\s+", text or "", re.M))


def test_axis_short_name_strips_desc():
    assert _axis_short_name("Tourism & Visitor Strategy: hotels (Hilton)") == (
        "Tourism & Visitor Strategy"
    )
    assert _axis_short_name("零售投资者：散户") == "零售投资者"


def test_count_bullets_ignores_nested_headers():
    md = (
        "## Nested Role Title\n"
        "- **A** — one\n"
        "- **B** — two\n"
        "* C — three\n"
    )
    assert _count_bullets(md) == 3


def test_requested_axes_stats_align_with_preview_count():
    axes = [
        "Economic Policy Drivers: ministries",
        "Tourism & Visitor Strategy: STB",
        "Aviation & Transport Infrastructure: Changi",
    ]
    fake_content = {
        axes[0]: "- **MoF** — a\n- **MAS** — b\n",
        axes[1]: "## Nested\n- **STB** — a\n",
        axes[2]: "",
    }
    stats = []
    for axis in axes:
        content = fake_content.get(axis, "")
        stats.append({
            "short_name": _axis_short_name(axis),
            "count": _count_bullets(content),
            "axis_line": axis,
        })
    assert len(stats) == 3
    assert [s["short_name"] for s in stats] == [
        "Economic Policy Drivers",
        "Tourism & Visitor Strategy",
        "Aviation & Transport Infrastructure",
    ]
    assert stats[0]["count"] == 2
    assert stats[1]["count"] == 1
    assert stats[2]["count"] == 0
