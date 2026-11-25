"""The personal report, as a reader sees it.

Real saved runs (tests/fixtures/personal_reports/*.json.gz: intake, world,
assumptions, agents, results) are re-rendered with the CURRENT report code —
no LLM — and every check in report_lint must pass. A second group plants each
kind of defect that once shipped and makes sure the linter catches it.

Locally, `python backend/scripts/lint_personal_reports.py` does the same over
every case under backend/uploads/personal_cases.
"""

import gzip
import importlib.util
import json
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND / "app" / "services" / "personal"))

import report_v2 as rv  # noqa: E402
import report_lint as rl  # noqa: E402

_spec = importlib.util.spec_from_file_location("data_adapter_for_lint", BACKEND / "app" / "services" / "data_adapter.py")
_da = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_da)
RENDER = _da.md_body_to_html

FIXTURES = sorted((Path(__file__).parent / "fixtures" / "personal_reports").glob("*.json.gz"))


def _case(path):
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


@pytest.mark.parametrize("path", FIXTURES, ids=[p.name.split(".")[0] for p in FIXTURES])
def test_saved_runs_render_clean_with_current_code(path):
    c = _case(path)
    rep = rv.build_any_report(c["intake"].get("summary") or "", c["intake"], c["world"], c["assm"],
                              c["agents"], c["res"], complete_fn=None, use_llm=False)
    model = c["assm"].get("model") if c["intake"]["template"] == "generic" else None
    issues = rl.lint_report(rep["markdown"], model, c["intake"].get("lang") or "en", renderer=RENDER)
    assert issues == [], "\n".join(f"[{i['code']}] {i['section']}: {i['msg']}" for i in issues)


def test_fixtures_cover_both_templates_and_languages():
    cs = [_case(p)["intake"] for p in FIXTURES]
    assert {c["template"] for c in cs} == {"generic", "repeat_attempt"}
    assert {c.get("lang") for c in cs} >= {"zh", "en"}
    assert any(len(c.get("options") or []) >= 3 for c in cs)


# ── each defect that once reached the page ─────────────────────────────────

def _ex(spec):
    return "[[exhibit]]" + json.dumps(spec, ensure_ascii=False) + "[[/exhibit]]"


def _codes(md, model=None):
    return {i["code"] for i in rl.lint_report(md, model, "zh", renderer=RENDER)}


GOOD = "# T\n\n## 1. 结论\n\n正文。\n\n## 2. 结果\n\n| a | b |\n|---|---|\n| 1 | 2 |\n"


def test_clean_report_passes():
    assert _codes(GOOD) == set()


def test_catches_asterisks_left_on_screen():
    assert "literal_markup" in _codes(GOOD.replace("正文。", "**变量：**月薪 **"))


def test_catches_wide_tables_ragged_rows_and_empty_cells():
    wide = "| " + " | ".join("abcdefgh") + " |\n|" + "---|" * 8 + "\n| " + " | ".join("12345678") + " |\n"
    assert "table_too_wide" in _codes(GOOD + "\n" + wide)
    assert "table_ragged" in _codes(GOOD.replace("| 1 | 2 |", "| 1 | 2 | 3 |"))
    assert "table_empty_cell" in _codes(GOOD.replace("| 1 | 2 |", "| 1 |  |"))


def test_catches_empty_sections_and_numbering_gaps():
    assert "empty_section" in _codes(GOOD + "\n## 3. 空的\n\n")
    assert "numbering" in _codes(GOOD.replace("## 2.", "## 3."))


def test_catches_values_html_and_placeholders_that_should_not_show():
    assert "bad_value" in _codes(GOOD.replace("正文。", "中位数 None 万元"))
    assert "bad_value" in _codes(GOOD.replace("| 1 |", "| nan |"))
    assert "bad_value" in _codes(GOOD.replace("正文。", "range $None – 5"))
    # ordinary English is not a broken value
    assert "bad_value" not in _codes(GOOD.replace("正文。", "an undefined freelance role. None of them left."))
    assert "raw_html" in _codes(GOOD.replace("| 1 |", "| 1<br>2 |"))
    assert "template_left" in _codes(GOOD.replace("正文。", "选项 {label} 更好"))


def test_catches_internal_ids_shown_to_the_reader():
    model = {"params": {"salary_after": {"label": "毕业后月薪"}}, "dimensions": []}
    assert "id_leak" in _codes(GOOD.replace("正文。", "salary_after 往上 20%"), model)


def test_catches_broken_and_mislabelled_charts():
    assert "exhibit_json" in _codes(GOOD + "\n[[exhibit]]{not json}[[/exhibit]]\n")
    assert "exhibit_type" in _codes(GOOD + "\n" + _ex({"type": "pie", "series": [1]}))
    shape = {"type": "grouped_bars", "title": "t", "categories": ["a", "b"], "series": [{"name": "s", "data": [1]}]}
    assert "exhibit_shape" in _codes(GOOD + "\n" + _ex(shape))
    long = {"type": "grouped_bars", "title": "t", "categories": ["1049.6~1100.8"], "series": [{"name": "s", "data": [1]}]}
    assert "chart_label_long" in _codes(GOOD + "\n" + _ex(long))


def test_catches_worst_and_best_swapped_on_a_lower_is_better_measure():
    model = {"params": {}, "currency": "CNY",
             "dimensions": [{"id": "p", "label": "压力", "kind": "score", "better": "lower", "weight": 1}]}
    title = rv.dlabel(model["dimensions"][0], rv.Fmt("zh", "CNY"))
    swapped = {"type": "grouped_bars", "title": title, "categories": ["A"],
               "series": [{"name": "差的 10%", "data": [3.0]}, {"name": "中位数", "data": [5.0]},
                          {"name": "好的 10%", "data": [8.0]}]}
    assert "tail_direction" in _codes(GOOD + "\n" + _ex(swapped), model)
    right = dict(swapped, series=[{"name": "差的 10%", "data": [8.0]}, {"name": "中位数", "data": [5.0]},
                                  {"name": "好的 10%", "data": [3.0]}])
    assert "tail_direction" not in _codes(GOOD + "\n" + _ex(right), model)


def test_catches_text_the_renderer_drops():
    # a double-quoted Chinese phrase followed by English in brackets is deleted
    # by data_adapter._strip_bilingual_quotes
    md = GOOD.replace("正文。", '他说"这条路风险很大而且很难回头"(risky) 然后离开了。')
    assert "text_dropped" in _codes(md)


def test_world_section_drops_echoed_parameter_ids():
    import decision_report as dr
    world = {"summary": "s", "nodes": [{"name": "我", "kind": "self", "role": "月薪（monthly_salary）"}],
             "key_variables": ["MBA毕业后薪资（post_mba_salary）", "Income (monthly_income)"], "risks": []}
    sec = dr._sec_world(world, rv.Fmt("zh", "CNY"), "")
    assert "post_mba_salary" not in sec and "monthly_salary" not in sec and "MBA毕业后薪资" in sec


def test_english_report_with_chinese_punctuation_is_flagged():
    import report_lint as rl
    md = "## 1. Conclusion\n\n- **Net worth**（weight 4）：median $1M.\n"
    codes = [i["code"] for i in rl.lint_report(md, None, "en", render=False)]
    assert "mixed_punctuation" in codes
    md_ok = "## 1. Conclusion\n\n- **Net worth** (weight 4): median $1M.\n"
    assert "mixed_punctuation" not in [i["code"] for i in rl.lint_report(md_ok, None, "en", render=False)]
