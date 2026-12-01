"""Scenario records shared by the sandbox, survey and experiment engines."""

from __future__ import annotations

import json
import logging
import math

logger = logging.getLogger(__name__)


def interval(values):
    """Observed median and central 80% of repeated simulated results."""
    ordered = sorted(values)
    if not ordered:
        return None

    def percentile(p):
        index = (len(ordered) - 1) * p
        lo, hi = math.floor(index), math.ceil(index)
        return ordered[lo] + (ordered[hi] - ordered[lo]) * (index - lo)

    return {"p10": percentile(0.1), "p50": percentile(0.5), "p90": percentile(0.9)}


def report_section(results, fmt_value, *, question="", complete_fn=None):
    scenarios = results.get("scenarios")
    if not scenarios:
        return []
    zh = results.get("lang") == "zh"
    try:
        from .narrative_writer import report_highlights
    except ImportError:  # standalone
        from narrative_writer import report_highlights  # type: ignore

    lines = ["### 情景与重复模拟" if zh else "### Scenarios and repeated simulations", ""]
    highlights = report_highlights(question, results, fmt_value, complete_fn, lang=results.get("lang") or "en")
    for highlight in highlights:
        lines.extend([highlight, ""])
    repetition = results.get("repetitions") or {}
    if repetition:
        count = repetition["count"]
        labels = {
            "per_scenario": (f"每个分支 {count} 次重复结算", f"{count} settlement replays per scenario"),
            "paired_panels": (f"{count} 次分层重抽样", f"{count} paired panel resamples"),
            "assignment_runs": (f"{count} 次独立分配与筛选（含首次）", f"{count} independent assignment runs, including the original"),
        }
        chinese_label, english_label = labels[repetition["unit"]]
        lines += [f"**{chinese_label if zh else english_label}**", "", repetition["method"], ""]
        if repetition.get("coverage"):
            coverage = [f"{item['ai']}/{item['screenings']}" for item in repetition["coverage"]]
            lines += [("各轮完整 AI 评审数 · " if zh else "Complete AI screenings per run · ") + ", ".join(coverage), ""]
    for scenario in scenarios:
        display = []
        for metric in scenario["metrics"]:
            value = fmt_value(metric["value"], metric["unit"])
            bounds = metric.get("range")
            if bounds:
                lo, hi = (fmt_value(bounds[k], metric["unit"]) for k in ("p10", "p90"))
                value += f" (P10–P90 {lo}–{hi})"
            if metric.get("reruns"):
                values = ", ".join(fmt_value(v, metric["unit"]) for v in metric["reruns"])
                value += f" ({'复跑' if zh else 'reruns'} {values})"
            display.append(f"{metric['label']} {value}")
        lines.append(f"- **{scenario['label']}** · " + " · ".join(display))
    return [*lines, ""]


def fmt_metric(value, unit, money=None):
    if unit == "money" and money:
        return money(value)
    if unit == "ratio":
        return f"{value:.1%}"
    if unit == "pp":
        return f"{value * 100:+.1f} pp"
    return f"{value:,}"


def saved_record(roster, storylines, actions):
    """Return a versioned record whose actors and parent posts resolve by ID."""
    actors = {member["id"] for member in roster}
    scenarios = {story["key"] for story in storylines}
    if len(actors) != len(roster) or len(scenarios) != len(storylines):
        raise ValueError("Duplicate actor or storyline ID")
    posts = {}
    seen = set()
    for action in actions:
        if action["id"] in seen or action["agent_id"] not in actors or action["scenario_id"] not in scenarios:
            raise ValueError(f"Invalid action or actor reference for {action['id']}")
        seen.add(action["id"])
        if action["action_type"] == "CREATE_POST":
            posts[action["id"]] = action["scenario_id"]
        elif posts.get(action.get("reply_to")) != action["scenario_id"]:
            raise ValueError(f"Invalid reply parent for {action['id']}")
    return {"record_version": 2, "roster": roster, "storylines": storylines, "actions": actions}


class ScenarioRecord:
    def __init__(self):
        self.roster = []
        self.storylines = []
        self.actions = []

    def participant(self, agent_id, name, agent_type, role, *, group="", profile=None):
        self.roster.append({"id": agent_id, "name": name, "type": agent_type, "role": role,
                            "group": group, "record_profile": profile or {}})

    def storyline(self, key, label, **details):
        self.storylines.append({"key": key, "label": label, **details})

    def post(self, scenario, round_num, agent_id, content, source, *, summary="", reference=None):
        return self._action("CREATE_POST", scenario, round_num, agent_id, content, source,
                            summary=summary, reference=reference)

    def reply(self, post, round_num, agent_id, content, source, *, reference=None):
        return self._action("CREATE_COMMENT", post["scenario_id"], round_num, agent_id, content, source,
                            reply_to=post["id"], reference=reference)

    def _action(self, kind, scenario, round_num, agent_id, content, source, **details):
        event = {
            "id": f"event-{len(self.actions) + 1}",
            "scenario_id": scenario,
            "round_num": round_num,
            "action_type": kind,
            "agent_id": agent_id,
            "action_args": {"content": content},
            "source": source,
            **details,
        }
        self.actions.append(event)
        return event

    def payload(self):
        return saved_record(self.roster, self.storylines, self.actions)

    def debrief(self, posts, complete_fn, lang, *, cancel_check=None):
        """Ask real simulated participants to respond after their outcomes are locked."""
        if complete_fn is None:
            return
        by_scenario = {}
        for post in posts:
            if post["source"] == "ai" and post["action_args"]["content"]:
                by_scenario.setdefault(post["scenario_id"], []).append(post)
        requests = {}
        for group in by_scenario.values():
            if len(group) < 2:
                continue
            for i, target in enumerate(group):
                speaker = group[(i + 1) % len(group)]
                if speaker["agent_id"] != target["agent_id"]:
                    requests[target["id"]] = (target, speaker)
        if not requests:
            return
        if cancel_check:
            cancel_check()
        prompts = [
            {"reply_to": target["id"], "speaker_statement": speaker["action_args"]["content"],
             "target_statement": target["action_args"]["content"]}
            for target, speaker in requests.values()
        ]
        instruction = (
            "Participants already submitted independent answers or decisions. In a separate debrief, "
            "respond as the speaker to the target statement, using the speaker's recorded perspective. "
            "Keep each reply brief and grounded in the provided statements. Do not invent numbers "
            "or change any decisions. Return only a JSON array of objects with reply_to and text. "
            + ("Write in Simplified Chinese." if lang == "zh" else "Write in English.")
        )
        try:
            raw = complete_fn(instruction, json.dumps(prompts, ensure_ascii=False))
            entries = json.loads(raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip())
        except (ValueError, AttributeError):
            return
        except Exception as exc:
            logger.warning("Scenario debrief failed: %s", exc)
            return
        if not isinstance(entries, list):
            return
        for entry in entries:
            if not isinstance(entry, dict) or not isinstance(entry.get("reply_to"), str):
                continue
            pair = requests.pop(entry["reply_to"], None)
            content = entry.get("text")
            if pair and isinstance(content, str) and content.strip():
                target, speaker = pair
                self.reply(target, max(2, target["round_num"] + 1), speaker["agent_id"], content.strip()[:300],
                           "ai_debrief", reference=speaker["id"])
