"""Select and render report findings backed by settled scenario results."""

from __future__ import annotations

import json
import logging

logger = logging.getLogger(__name__)


def _candidate_findings(results):
    scenarios = results.get("scenarios") or []
    if not scenarios:
        return []
    baseline = scenarios[0]
    originals = {(m["label"], m["unit"]): m["value"] for m in baseline["metrics"]}
    comparisons = []
    for scenario in scenarios:
        for metric in scenario["metrics"]:
            name, unit = metric["label"], metric["unit"]
            observed = metric["value"]
            reruns = metric.get("reruns")
            if reruns:
                values = [observed, *reruns]
                if min(values) != max(values):
                    comparisons.append({
                        "scenario": scenario["label"], "metric": name, "unit": unit,
                        "observed": observed, "reruns": reruns,
                    })
            elif scenario is not baseline and unit in ("ratio", "money") and (name, unit) in originals:
                before = originals[name, unit]
                if before != observed:
                    comparisons.append({
                        "baseline": baseline["label"], "scenario": scenario["label"], "metric": name,
                        "unit": unit, "baseline_value": before, "observed": observed,
                    })
    return comparisons[:16]


def _render_finding(finding, fmt_value, zh):
    scenario, metric, unit = (finding[k] for k in ("scenario", "metric", "unit"))
    if "reruns" in finding:
        values = [finding["observed"], *finding["reruns"]]
        low, high = (fmt_value(v, unit) for v in (min(values), max(values)))
        if zh:
            return f"「{scenario}」的「{metric}」在各次筛选中介于 {low} 至 {high}。"
        return f"In {scenario}, {metric} ranged from {low} to {high} across the assignment runs."

    baseline = finding["baseline"]
    before, after = finding["baseline_value"], finding["observed"]
    delta = after - before
    delta_unit = "pp" if unit == "ratio" else unit
    change = fmt_value(abs(delta), delta_unit).lstrip("+")
    if zh:
        direction = "高" if delta > 0 else "低"
        return f"「{scenario}」的「{metric}」较「{baseline}」{direction} {change}。"
    direction = "higher" if delta > 0 else "lower"
    return f"In {scenario}, {metric} was {change} {direction} than in {baseline}."


def report_highlights(question, results, fmt_value, complete_fn=None, *, lang="zh"):
    """The model can prioritize known finding IDs. All shown text comes from Python."""
    facts = _candidate_findings(results)
    if not facts:
        return []
    by_id = {str(index): fact for index, fact in enumerate(facts, 1)}
    picked = list(by_id)[:2]
    if complete_fn is not None:
        payload = {
            "comparisons": by_id,
            "repetitions": results.get("repetitions"),
        }
        prompt = "Question:\n" + question + "\n\n" + json.dumps(payload, ensure_ascii=False)
        try:
            raw = complete_fn(
                'Pick up to two findings most relevant to the original question. '
                'Return JSON only, in the form {"highlight_ids": ["1", "2"]}. '
                'Use only IDs from comparisons.',
                prompt,
            ).strip()
            raw = raw.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            selected = json.loads(raw).get("highlight_ids")
            if isinstance(selected, list):
                valid = [key for key in selected if isinstance(key, str) and key in by_id]
                picked = list(dict.fromkeys(valid))[:2] or picked
        except (AttributeError, ValueError):
            pass
        except Exception as exc:  # noqa: BLE001
            logger.warning("Report highlight selection failed: %s", exc)
    return [_render_finding(by_id[key], fmt_value, lang == "zh") for key in picked]
