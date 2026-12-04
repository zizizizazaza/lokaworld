"""
report_v2.py — reports for any personal decision, with the agent layer.

* generic template: a full report built here from generic_engine output
* repeat_attempt template: the v1 startup report (decision_report) plus the
  agent section, renumbered

Figures come from the engine and agent records. The narrative call supplies
framing, storyline prose and ways to check existing assumptions. Its numbers
are audited against the provided facts.
"""

from __future__ import annotations

import json
import math
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from . import decision_report as dr
    from . import generic_engine as ge
except ImportError:  # standalone
    import decision_report as dr  # type: ignore
    import generic_engine as ge  # type: ignore

CompleteFn = Callable[[str, str], str]
Fmt = dr.Fmt
_exhibit = dr._exhibit


# ───────────────────────────────────────────────────────────── formatting ──

def fmt_val(kind: str, v: Optional[float], f: Fmt, cur: Optional[str] = None) -> str:
    """cur = the param's own currency when it is not the report's (money:
    the amount in that currency; fx: how much of the report's one unit buys)."""
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return "—"
    if kind == "money":
        return Fmt("zh" if f.zh else "en", cur).money(v) if cur and cur != f.cur else f.money(v)
    if kind == "fx":
        return _fx_text(cur, v, None, f)
    if kind == "prob":
        return f.pct(v)
    if kind == "ratio":
        return f.pct(v) if abs(v) <= 1.5 else f"{v:g}"
    if kind == "months":
        return f.months(v)
    if kind in ("days", "weeks", "years"):
        s = f"{v:.1f}".rstrip("0").rstrip(".")
        unit = {"days": "天", "weeks": "周", "years": "年"}[kind]
        return f.t(f"{s} {unit}", f"{s} {kind[:-1] if v == 1 else kind}")
    if kind == "score":
        return f"{v:.1f}/10"
    a = abs(v)
    return f"{v:,.0f}" if a >= 100 else (f"{v:.2f}".rstrip("0").rstrip(".") if a < 10 else f"{v:.1f}")


def _fx_text(cur: Optional[str], v: float, hi: Optional[float], f: Fmt) -> str:
    """An exchange rate as people quote it: 1 港币 = 0.92 元, or the other
    way round when one unit is worth little (1 USD = 149 JPY, not 0.0067).
    hi given → a range: 1 港币 = 0.88–0.96 元."""
    def name(c):
        return dr.CUR_ZH.get(c, c or "?").strip() if f.zh else (c or "?")
    frm, to = name(cur), name(f.cur)
    lo = v
    if v > 0 and v < 0.1:                                   # quote the inverse
        frm, to = to, frm
        lo, hi = 1.0 / v, (1.0 / hi if hi else None)
        if hi is not None:
            lo, hi = min(lo, hi), max(lo, hi)
    num = f"{lo:.4g}" if hi is None else f"{lo:.4g}–{hi:.4g}"
    return f"1 {frm} = {num} {to}"


def _link_text(title: str) -> str:
    """A web page's title as link text: markdown characters out (a paper's
    title "significant at: ** 1%, * 5%" printed its asterisks), one line."""
    t = re.sub(r"[*_`\[\]<>|#]+", " ", str(title or ""))
    t = re.sub(r"\s+", " ", t).strip()
    return t[:140] + ("…" if len(t) > 140 else "")


def pval(p: Dict[str, Any], v: Optional[float], f: Fmt) -> str:
    """A parameter's value in its own unit and currency."""
    return fmt_val(p.get("kind") or "number", v, f, p.get("currency"))


def _shown_up(p: Dict[str, Any], direction: str) -> bool:
    """Whether "above" reads as above once displayed: an exchange rate quoted
    the other way round (1 USD = 149 JPY) turns above into below."""
    up = direction == "above"
    if p.get("kind") == "fx" and 0 < (p.get("value") or 0) < 0.1:
        up = not up
    return up


def prange(p: Dict[str, Any], f: Fmt, sep: str = " – ") -> str:
    """A parameter's range; an exchange rate is written once (1 港币 = 0.88–0.96 元)."""
    if p.get("kind") == "fx" and p.get("low") is not None and p.get("high") is not None:
        return _fx_text(p.get("currency"), p["low"], p["high"], f)
    return f"{pval(p, p['low'], f)}{sep}{pval(p, p['high'], f)}"


def fmt_dim(dim: Dict[str, Any], v: Optional[float], f: Fmt) -> str:
    if dim["kind"] == "measure":
        return fmt_measure(dim.get("unit") or "number", v, f)
    return f.money(v) if dim["kind"] == "money" else (f"{v:.1f}/10" if v is not None else "—")


def fmt_measure(unit, value, f):
    native = ("prob", "ratio", "score", "months", "days", "weeks", "years")
    if unit in native or value is None or not math.isfinite(value):
        return fmt_val(unit, value, f)
    number = f"{value:,.2f}".rstrip("0").rstrip(".")
    if unit == "money":
        if f.zh:
            return f"{number} {dr.CUR_ZH.get(f.cur, f.cur).strip()}"
        symbol = dr.CUR_SYM.get(f.cur)
        return f"{symbol}{number}" if symbol else f"{number} {f.cur}"
    if unit in ("number", "count"):
        return number
    return f"{number} {_inline(unit)}"


def dlabel(d: Dict[str, Any], f: Fmt) -> str:
    """Dimension label, with the direction when lower is better."""
    label = f.t("期末净资产", "Ending net worth") if d["kind"] == "money" else d["label"]
    return label + (f.t("（越低越好）", " (lower is better)") if d.get("better") == "lower" else "")


def _cred(p: Dict[str, Any], f: Fmt) -> str:
    sk = p.get("source_kind")
    if sk == "user":
        return f.t("🟢 你给的", "🟢 stated")
    if sk == "web":
        return f.t("🟢 有来源 ", "🟢 sourced ") + ", ".join(f"[{n}]" for n in p.get("citations") or [])
    if p.get("kind") == "score":
        return f.t("🔴 主观评分", "🔴 subjective score")
    return f.t("🟡 模型估计", "🟡 model estimate")


_BOLD_COLON = re.compile(r"\*\*([^*\n]+?)([：:])\*\*(?=[^\s*])")


def fix_md(md: str) -> str:
    """'**Label：**text' does not render as bold (a closing ** after
    punctuation must be followed by space or punctuation) — the reader saw the
    asterisks. Move the colon outside: '**Label**：text'."""
    return _BOLD_COLON.sub(lambda m: f"**{m.group(1)}**{m.group(2)}", md or "")


def _renumber(md: str) -> str:
    n = [0]

    def rep(m):
        n[0] += 1
        return f"## {n[0]}. "
    return re.sub(r"^## \d+\. ", rep, md, flags=re.M)


# ────────────────────────────────────────────────────────── agent section ──

def agents_section(rec: Dict[str, Any], f: Fmt, param_fmt: Callable[[str, float], str],
                   param_range: Optional[Callable[[str, float, float], str]] = None) -> str:
    """Who the agents were, what happened in each storyline, and how their
    choices moved the parameters."""
    if not rec:
        return ""
    cfg = rec.get("config") or {}
    stats = rec.get("stats") or {}
    roster = rec.get("roster") or []
    exploration = rec.get("exploration")
    lines = [f"## 9. {f.t('Agent 推演：身边的人会怎么做', 'Agent simulation: what the people around them do')}", ""]
    n_roles = len(rec.get("roles") or [])
    lines.append(f.t(
        f"{len(roster)} 个 agent（当事人 + {n_roles} 类身边的人和机构，共 {max(0, len(roster) - 1)} 个）在 {len(rec.get('storylines') or [])} 条故事线里"
        f"各走了 {cfg.get('rounds', '?')} 轮，共 {stats.get('calls', 0)} 次模型调用。每条故事线是模拟抽出的一个情景，"
        f"角色根据当轮已发生的事选择行动。",
        f"{len(roster)} agents (the person + {max(0, len(roster) - 1)} people and organisations in {n_roles} roles) played "
        f"{cfg.get('rounds', '?')} rounds in each of {len(rec.get('storylines') or [])} storylines — {stats.get('calls', 0)} "
        f"model calls. Each storyline is one life drawn from the simulation; agents only know what has happened so "
        f"far. Every round each agent picks one of a fixed set of actions."))
    miss = stats.get("members_missing", 0)
    turns = max(1, (len(roster) - 1) * cfg.get("rounds", 1) * max(1, len(rec.get("storylines") or [])))
    if (stats.get("calls") and stats.get("failed", 0) / max(1, stats["calls"]) > 0.2) or miss / turns > 0.2:
        lines += ["", f.t(f"⚠ 有 {stats.get('failed', 0)} 次调用、{miss} 个 agent 回合没有返回可用结果，按「先观望」处理。",
                          f"⚠ {stats.get('failed', 0)} calls and {miss} agent turns returned nothing usable and were "
                          f"treated as \"wait and see\".")]
    if rec.get("cast_fallback"):
        lines += ["", f.t("⚠ 模型没有返回可用的角色表，使用了通用角色，agent 的选择不影响参数。",
                          "⚠ The model returned no usable cast; generic roles were used and their choices move no parameter.")]
    sep = "、" if f.zh else ", "
    kind_zh = {"person": "身边的人", "organization": "机构", "market": "市场", "channel": "外部环境"}
    lines += ["", f"| {f.t('角色', 'Role')} | {f.t('人数', 'Agents')} | {f.t('权重', 'Influence')} | "
                  f"{f.t('可选动作', 'Possible actions')} |", "|---|---|---|---|"]
    prot = rec.get("protagonist") or {}
    lines.append(f"| {prot.get('name', '')}{f.t('（本人）', ' (the person)')} | 1 | 5 | "
                 f"{sep.join(c['label'] for c in prot.get('choices') or [])} |")
    for r in rec.get("roles") or []:
        kind = f.t(kind_zh.get(r.get("kind"), r.get("kind", "")), r.get("kind", ""))
        lines.append(f"| {r['name']}{f.t(f'（{kind}）', f' ({kind})')} | {r.get('members', 1)} | {r.get('influence', 3)} | "
                     f"{sep.join(c['label'] for c in r.get('choices') or [])} |")
    if not exploration and any((r.get("members") or 1) > 1 for r in rec.get("roles") or []):
        lines += ["", f.t("同一角色里的多个 agent 各有不同背景、各自做决定；算对假设的影响时，一个角色只按它的权重算一份，"
                          "不会因为人数多就压过别的角色。",
                          "Agents within a role have their own backgrounds and decide for themselves; when the "
                          "assumptions are moved, each role counts once, by its influence — a big group does not "
                          "outvote a single person just by being big.")]

    for s in rec.get("storylines") or []:
        lines += ["", f"### {s['label']}", ""]
        if s.get("narrative"):
            lines += [s["narrative"], ""]
        roles = rec.get("roles") or []
        groups = [r for r in roles if (r.get("members") or 1) > 1]
        singles = [r for r in roles if (r.get("members") or 1) <= 1]
        for ri, rd in enumerate(s.get("log") or []):
            facts = ("；" if f.zh else "; ").join(rd.get("facts") or []) or f.t("没有大事发生", "nothing major")
            lines.append(f"- **{rd['label']}**：{facts}" if f.zh else f"- **{rd['label']}**: {facts}")
            resp = rd.get("responses") or []
            # every group: how its members split, plus one of them in their words
            for g in groups:
                xs = [x for x in resp if x.get("role_id") == g["id"]]
                if not xs:
                    continue
                counts: Dict[str, int] = {}
                for x in xs:
                    counts[x["choice_label"]] = counts.get(x["choice_label"], 0) + 1
                split = " · ".join(f"{k} {v}" for k, v in sorted(counts.items(), key=lambda kv: -kv[1]))
                voice = next((x for x in xs[ri % len(xs):] + xs if x.get("say")), None)
                lines.append(f"  - {g['name']}" + f.t(f"（{len(xs)} 人：{split}）", f" ({len(xs)} agents: {split})")
                             + (f"——{voice['name']}：{voice['say']}" if voice and f.zh else
                                f" — {voice['name']}: {voice['say']}" if voice else ""))
            # individuals: three per round, rotating, so each one is heard over the rounds
            if singles:
                pick = [singles[(ri * 3 + j) % len(singles)] for j in range(min(3, len(singles)))]
                for r in pick:
                    x = next((x for x in resp if x.get("role_id") == r["id"] and x.get("say")), None)
                    if x:
                        lines.append(f"  - {x['name']}〔{x['choice_label']}〕{x['say']}")
            d = rd.get("decision")
            if d:
                lines.append(f"  - **{d['name']}**〔{d['choice_label']}〕{d.get('say', '')}")

    if exploration:
        lines += ["", f.t("角色行动用来提示值得核实的条件，数值模拟按报告列出的输入计算。",
                          "Role actions suggest conditions to verify. The numerical simulation uses the inputs listed in the report.")]
        return "\n".join(lines)

    cal = rec.get("calibration") or {}
    lines += ["", f"### {f.t('agent 的选择如何改变了假设', 'How the agents moved the assumptions')}", ""]
    if not cal:
        lines.append(f.t("agent 的选择没有触及任何可调的假设，数字全部沿用原假设。",
                         "No agent choice touched an adjustable assumption; every number keeps its original value."))
    else:
        lines.append(f.t(
            "每个动作事先声明会把哪些假设往上或往下推；按 agent 实际选的动作计算。同一角色内取平均，角色之间按影响力加权，"
            "表态次数越多，模拟中的调节权重越高。表中的权重由模拟规则计算，表示这次推演把假设往哪个方向调整了多少。",
            "Each action declares in advance which assumptions it pushes up or down, and the action an agent actually "
            "chose is what counts. Members of a role are averaged and roles weighted by influence, so headcount buys "
            "no extra say. The more agent decisions bear on an assumption (more agents, rounds, storylines), the further "
            "it moves toward their collective lean. The adjustment weight is computed by the simulation rule."))
        # before → after and the range share one column (7 columns overflowed the panel)
        lines += ["", f"| {f.t('假设', 'Assumption')} | {f.t('agent 前 → 后（合理区间）', 'Before → after (range)')} | "
                      f"{f.t('集体倾向', 'Lean')} | {f.t('调节权重', 'Adjustment weight')} | "
                      f"{f.t('主要推动', 'Main drivers')} |", "|---|---|---|---|---|"]
        for pid, c in sorted(cal.items(), key=lambda kv: -abs(kv[1]["after"] - kv[1]["before"]) /
                             max(1e-9, kv[1]["high"] - kv[1]["low"])):
            seen_drv, drv_items = set(), []
            for d in c.get("drivers") or []:
                key = (re.split(r"（| \(", d["agent"])[0], d["choice"])
                if key not in seen_drv:
                    seen_drv.add(key)
                    who = d["agent"] if f.zh else re.sub(r"（(\d+/\d+)）", r" (\1)", d["agent"])   # older records
                    drv_items.append(f"{who}·{d['choice']}")
            drv = f.t("；", "; ").join(drv_items[:3])
            lean = c.get("signal", 0.0)
            lean_s = (f.t("往上", "up") if lean > 0 else f.t("往下", "down")) + f" {abs(lean) * 100:.0f}%" \
                if abs(lean) >= 0.005 else f.t("相互抵消", "balanced")
            conf = c.get("confidence")
            rng = (param_range(pid, c["low"], c["high"]) if param_range
                   else f"{param_fmt(pid, c['low'])} – {param_fmt(pid, c['high'])}")
            b_s, a_s = param_fmt(pid, c["before"]), param_fmt(pid, c["after"])
            # a move too small to show at display precision: "6.0/10 → 6.0/10" read as a glitch
            moved = f"{b_s} → {a_s}" if b_s != a_s else f.t(f"{b_s}（几乎没变）", f"{b_s} (barely moved)")
            lines.append(f"| {c['label']} | {moved}"
                         f"{f.t(f'（{rng}）', f' ({rng})')} | {lean_s} | "
                         f"{'—' if conf is None else f'{conf * 100:.0f}%'}{f.t('（', ' (')}{c.get('n', 0)}{f.t('）', ')')} | "
                         f"{drv or '—'} |")
    return "\n".join(lines)


# ─────────────────────────────────────────────────────── generic sections ──

def _olbl(res: Dict[str, Any]) -> Dict[str, str]:
    return {o["id"]: o["label"] for o in res["options"]}


def _ensemble_note(res: Dict[str, Any], f: Fmt) -> str:
    ens = res.get("ensemble")
    if not ens or ens.get("n", 1) < 2:
        return ""
    if ens.get("stable"):
        n = ens["n"]
        return f.t(f"{n} 个独立搭建的模型都得出这个结论。", f" All {n} independently built models reach this conclusion.")
    return f.t("不同建模假设下，领先方案有变化，各模型结果见附录。",
               " The leading option varies across modeling assumptions. See the appendix for each model's results.")


def conclusion_generic(res: Dict[str, Any], model: Dict[str, Any], f: Fmt) -> str:
    unmet = [i for i in model.get("open_problem_items") or [] if i["code"] == "confirmed_condition"]
    if unmet:
        labels = f.t("、", ", ").join(_inline(i["label"]) for i in unmet)
        return f.t(f"本次模拟没有满足已确认的条件「{labels}」，因此无法给出可靠的选项建议。",
                   f"This run did not meet the confirmed conditions ({labels}), so it could not give a reliable recommendation.")
    if res.get("fixed_cash_schedule"):
        overview = _cash_overview_text(res.get("cash_overview") or {}, res, f)
        if overview:
            return overview
        best = _olbl(res)[res["best"]]
        return f.t(f"按已确认的收支和比较期，「{best}」的期末收支净额最高。",
                   f'With the confirmed cash flows and horizon, "{best}" has the highest net scheduled balance.')
    cash = _cash_limit(res, model, f)
    overview = _cash_overview_text(res.get("cash_overview") or {}, res, f)
    comparison = res.get("comparison")
    if comparison and comparison["criteria"]:
        return f.t("", " ").join(filter(None, [_comparison_text(comparison, res, f), overview or cash]))
    if overview and len(model["dimensions"]) == 1 and model["dimensions"][0]["kind"] == "money":
        return overview
    if cash:
        best = res["best"]
        label = _olbl(res)[best]
        return cash + f.t(f"暂定结果中，「{label}」的平均综合得分最高。",
                          f' In the provisional results, "{label}" has the highest average overall score.')
    return f.t("", " ").join(filter(None, [_conclusion_core(res, model, f) + _ensemble_note(res, f), overview]))


def _comparison_text(comparison, res, f):
    labels = _olbl(res)
    sep = f.t("、", ", ")
    parts = []
    for c in comparison["criteria"]:
        d = c["dimension"]
        label = _inline(f.t("期末净资产", "Ending net worth") if d["kind"] == "money" else d["label"])
        if c.get("status") == "inconsistent":
            parts.append(f.t(f"各模型对「{label}」的固定数值计算不一致，暂时无法比较。",
                             f"The models disagree on the fixed calculation for {label}."))
            continue
        figures = sep.join(f"「{_inline(labels[o])}」{fmt_dim(d, value, f)}" if f.zh else
                           f'"{_inline(labels[o])}" {fmt_dim(d, value, f)}' for o, value in c["values"].items())
        leaders = sep.join(f"「{_inline(labels[o])}」" if f.zh else f'"{_inline(labels[o])}"' for o in c["leaders"])
        lead = (f.t(f"{leaders}并列领先", f"{leaders} tie for the lead") if len(c["leaders"]) > 1 else
                f.t(f"{leaders}领先", f"{leaders} leads"))
        basis = "" if c["exact"] else f.t("按模拟平均值，", "On simulated averages, ")
        if d["kind"] == "score":
            label += f.t("（主观估计）", " (subjective estimate)")
        parts.append(f.t(f"{label}方面，{basis}{lead}。{figures}。", f"For {label}, {basis}{lead}. {figures}."))
    if comparison["mode"] == "criteria":
        parts.append(f.t("各项指标需要按你的偏好取舍。", "Use your priorities to weigh the separate outcomes."))
    return f.t("", " ").join(parts)


def _cash_overview_text(overview, res, f):
    ending = (overview.get("cash_end") or {}).get("values") or {}
    missed = (overview.get("cash_first_missed") or {}).get("values") or {}
    gaps = (overview.get("cash_first_gap") or {}).get("values") or {}
    if not ending:
        return ""
    month = overview["cash_end"]["month"]
    parts = []
    for o, label in _olbl(res).items():
        end, timing, gap = ending.get(o), missed.get(o, {}), gaps.get(o, {})
        if not end:
            continue
        cash = fmt_measure("money", end["p50"], f)
        prefix = "" if end["exact"] else f.t("中位数为 ", "has a median of ")
        prefix_en = "has " if end["exact"] else prefix
        line = f.t(f"「{_inline(label)}」第 {month} 月末现金{prefix} {cash}。",
                   f'"{_inline(label)}" {prefix_en}{cash} in cash at month {month}.')
        if timing.get("p50") is not None and gap.get("p50") is not None:
            t, amount = timing["p50"], fmt_measure("money", gap["p50"], f)
            if end["exact"] and timing["share"] == 1 and timing["exact"] and gap["exact"]:
                line += f.t(f"第 {t:g} 个月首次无法足额付款，当时缺 {amount}。",
                            f" Its first missed payment is in month {t:g}, with a shortfall of {amount}.")
            else:
                rate = f.pct(timing["share"])
                line += f.t(f"{rate} 的模拟出现付款缺口。发生缺口时，首次发生月份的中位数为第 {t:g} 月，当时缺口中位数为 {amount}。",
                            f" {rate} of simulated lives have a payment shortfall. Among those lives, the first shortfall "
                            f"is in month {t:g} at the median, with a median gap of {amount}.")
        parts.append(line)
    same_cohort = all(s["models"] == (res.get("ensemble") or {}).get("n", 1) for s in ending.values())
    if len(ending) == 2 and same_cohort and all(s["exact"] for s in ending.values()):
        low, high = sorted(ending, key=lambda o: ending[o]["p50"])
        delta = ending[high]["p50"] - ending[low]["p50"]
        if delta > 0.005:
            amount = fmt_measure("money", delta, f)
            parts.append(f.t(f"期末「{_inline(_olbl(res)[high])}」多留 {amount}现金。",
                             f'"{_inline(_olbl(res)[high])}" ends with {amount} more cash.'))
    return f.t("", " ").join(parts)


def _cash_limit(res, model, f) -> str:
    options = _olbl(res)
    members = [model, *(model.get("members") or [])]
    counts = dict.fromkeys(options, 0)
    gaps = {o: [] for o in options}
    for member in members:
        issues = [i for i in member.get("open_problem_items") or [] if i["code"] == "cash_negative"]
        for key, label in options.items():
            issue = next((i for i in issues if i.get("option") == key or i.get("label") == label), None)
            if issue:
                counts[key] += 1
                if issue.get("typical_shortfall") is not None:
                    gaps[key].append(abs(issue["typical_shortfall"]))
    if not any(counts.values()):
        return ""
    details = []
    for o, n in counts.items():
        if not n:
            continue
        text = f.t(f"「{options[o]}」有 {n} 个模型未交代资金耗尽后怎么办",
                   f'{n} models for "{options[o]}" leave the cash shortfall unresolved')
        if gaps[o]:
            lo, hi = f.money(min(gaps[o])), f.money(max(gaps[o]))
            amount = lo if lo == hi else f"{lo}–{hi}"
            text += f.t(f"（出现持续缺口的情景里，典型缺口约 {amount}）",
                        f" (a typical persistent shortfall of about {amount})")
        details.append(text)
    return f.t(
        f"本次合并了 {len(members)} 个模型，{'，'.join(details)}。相关的资金用量、期末净资产和综合比较需在补齐资金安排后重算。",
        f"The results pool {len(members)} models. {'. '.join(details)}. Recalculate the affected funding, "
        "net worth, and overall comparison once the cash shortfall has been addressed.")


def _conclusion_core(res: Dict[str, Any], model: Dict[str, Any], f: Fmt) -> str:
    ol = _olbl(res)
    best, run = res["best"], res.get("runner_up")
    pb = res["per_option"][best]["p_best"]
    if run is None:
        return f.t(f"只有一个选项「{ol[best]}」。", f"There is only one option, \"{ol[best]}\".")
    dims = model.get("dimensions") or []
    if dims and all(d["kind"] == "score" for d in dims):
        names = f.t("、", ", ").join(dlabel(d, f) for d in dims)
        return f.t(f"按目前对{names}的主观估计，「{ol[best]}」平均得分最高。先核实下文会影响选择的条件，再决定如何取舍。",
                   f'With the current estimates for {names}, "{ol[best]}" has the highest average score. '
                   "Verify the conditions below before deciding how to weigh those trade-offs.")

    # Frequency of winning and average score can rank the options differently.
    most = max(res["options"], key=lambda o: res["per_option"][o["id"]]["p_best"])["id"]
    if most != best:
        pm = res["per_option"][most]["p_best"]
        s = f.t(f"按当前假设和权重，「{ol[best]}」平均综合得分最高。「{ol[most]}」领先的次数最多，占 {f.pct(pm)} 的模拟情景。",
                f'With the current assumptions and weights, "{ol[best]}" has the highest average score. '
                f'"{ol[most]}" leads most often, in {f.pct(pm)} of simulated scenarios.')
    else:
        s = f.t(f"按当前假设和权重，「{ol[best]}」平均综合得分最高，在 {f.pct(pb)} 的模拟情景中领先。",
                f'With the current assumptions and weights, "{ol[best]}" has the highest average score '
                f'and leads in {f.pct(pb)} of simulated scenarios.')
    money = next((d for d in dims if d["kind"] == "money"), None)
    if money:
        med = {o: res["per_option"][o].get("dims", {}).get(money["id"], {}).get("p50") for o in (best, run)}
        if None not in med.values():
            a, b = (fmt_dim(money, med[o], f) for o in (best, run))
            label = dlabel(money, f)
            s += f.t(f"{label}的中位数，「{ol[best]}」为 {a}，「{ol[run]}」为 {b}。",
                     f' At the end of the simulated period, median {label.lower()} is {a} for "{ol[best]}" and {b} for "{ol[run]}".')
    return s


def _inline(text: Any) -> str:
    """Model-authored question or explanation, confined to one Markdown line."""
    return re.sub(r"([\\`*_\[\]<>])", r"\\\1", " ".join(str(text or "").split()))


def _money_difference_text(answer, res, f) -> str:
    values = answer.get("values") or {}
    if not all(values.get(k) is not None for k in ("p10", "p50", "p90")):
        return ""
    labels = _olbl(res)
    option, against = labels.get(answer.get("option")), labels.get(answer.get("against"))
    if not option or not against:
        return ""
    periods = res["horizon_months"]
    lo, mid, hi = (f.money(values[k]) for k in ("p10", "p50", "p90"))
    return f.t(f"第 {periods} 个月末，逐条模拟比较「{option}」减去「{against}」的净财富，"
               f"差额的中位数为 {mid}（第 10–90 百分位为 {lo}–{hi}）。",
               f"At month {periods}, the median of the per-life net worth differences "
               f"({option} minus {against}) is {mid} (10th–90th percentile {lo}–{hi}).")


def _cash_answer_text(answer, res, f):
    values = answer.get("values") or {}
    if not values:
        if answer.get("scenario_missing") or answer.get("variant_key"):
            return f.t("本次未能用指定的改动条件算出这项现金结果。",
                       "This run could not calculate this cash outcome under the requested change.")
        return f.t("本次没有得到这项现金账本结果。", "This run did not produce the requested cash-ledger result.")
    kind = answer["request_kind"]
    month = answer["month"]
    labels = _olbl(res)
    parts = []
    for oid, stat in values.items():
        option = _inline(labels[oid])
        if kind == "cash_can_pay":
            prob = stat["probability"]
            if prob == 1:
                result = f.t(f"能按时付清截至第 {month} 月的全部应付款。",
                             f"can make every scheduled payment through month {month} on time.")
            elif prob == 0:
                result = f.t(f"无法按时付清截至第 {month} 月的全部应付款。",
                             f"cannot make every scheduled payment through month {month} on time.")
            else:
                result = f.t(f"在 {f.pct(prob)} 的情景中能按时付清截至第 {month} 月的全部应付款。",
                             f"can make every scheduled payment through month {month} on time in {f.pct(prob)} of scenarios.")
        elif "p50" not in stat:
            result = f.t(f"截至第 {month} 月，未出现这项现金事件。", f"did not encounter the requested cash event through month {month}.")
        else:
            is_time = kind in ("cash_zero_month", "cash_first_missed")
            fmt = (lambda x: f.t(f"第 {x:g} 个月", f"month {x:g}")) if is_time else f.money
            mid = fmt(stat["p50"])
            if not stat.get("exact"):
                lo, hi = fmt(stat["p10"]), fmt(stat["p90"])
                mid = f.t(f"{mid}（中位数，第 10–90 百分位为 {lo}–{hi}）", f"{mid} (median, 10th–90th percentile {lo}–{hi})")
            if kind == "cash_zero_month":
                result = f.t(f"首次月末现金为零出现在 {mid}。", f"first has no cash left at the end of {mid}.")
            elif kind == "cash_first_missed":
                result = f.t(f"{mid} 首次无法足额付款。", f"first cannot make a scheduled payment in full in {mid}.")
            elif kind == "cash_unpaid" and answer.get("at_first_miss"):
                result = f.t(f"首次无法足额付款时，缺口为 {mid}。", f"has a shortfall of {mid} at the first missed payment.")
            elif kind == "cash_unpaid":
                result = f.t(f"截至第 {month} 月末，待付缺口为 {mid}。", f"has {mid} in outstanding scheduled payments at month {month}.")
            elif kind == "cash_min":
                result = f.t(f"截至第 {month} 月末，现金最低为 {mid}。", f"has a minimum cash balance of {mid} through month {month}.")
            else:
                result = f.t(f"第 {month} 月末现金为 {mid}。", f"has {mid} in cash at month {month}.")
        count = stat.get("models")
        total = (res.get("ensemble") or {}).get("n", 1)
        if count and count < total:
            result += f.t(f"由 {total} 个模型中的 {count} 个算出。", f" Uses {count} of {total} models.")
        if 0 < stat["share"] < 1:
            result += f.t(f"该事件出现于 {f.pct(stat['share'])} 的情景。", f" This event occurs in {f.pct(stat['share'])} of scenarios.")
        parts.append(f.t(f"「{option}」{result}", f'"{option}" {result}'))
    scenario = _inline(answer.get("scenario_label"))
    lead = f.t(f"在「{scenario}」情景中，", f'Under "{scenario}", ') if scenario else ""
    return lead + f.t("", " ").join(parts)


def _answer_text(answer, res, model, f, *, brief=False) -> str:
    ol = _olbl(res)
    how = answer.get("how")
    sep = f.t("，", ", ")
    stop = f.t("。", ".")
    missing = f.t("本次没有得出这个问题的答案。", "This run did not answer this question.")
    total = (res.get("ensemble") or {}).get("n", 1)
    n = answer.get("models")
    coverage = (f.t(f"这项结果来自 {total} 个模型中的 {n} 个。", f" This uses {n} of the {total} models.")
                if n and n < total else "")
    if how == "cash":
        return _cash_answer_text(answer, res, f)
    if how == "compare":
        return conclusion_generic(res, model, f)
    if how == "event":
        rates = answer.get("rate") or {}
        applies = answer.get("applies_to")
        if applies is None:  # older result records did not distinguish a checked event from a missing one
            applies = [o for o in ol if rates.get(o)] or list(rates)
        values = [f"{ol[o]} {f.pct(rates[o])}" for o in applies if o in ol and o in rates]
        event = answer.get("event") or ""
        label = answer.get("event_label") or next(
            (e.get("label") for e in model.get("events") or [] if e["id"] == event), None)
        label = ge.event_display_label(event, label)
        if values and label:
            named = _inline(label)
            lead = f.t(f"「{named}」在各相关选项中的发生比例为 ", f"Share of lives with \"{named}\" by option: ")
            return lead + sep.join(values) + stop + coverage
        if values and not event:  # Old result records sometimes only saved the question and rates.
            return sep.join(values) + stop + coverage
        return missing
    if how == "risks":
        risks = []
        for event in answer.get("risks") or []:
            rates = event["rate"]
            values = [f"{ol[o]} {f.pct(rates[o])}" for o in ol if o in rates]
            if values:
                risks.append(f"{_inline(event['label'])}{f.t('（', ' (')}{sep.join(values)}{f.t('）', ')')}")
        return sep.join(risks) + stop + coverage if risks else missing
    if how == "money_difference":
        difference = _money_difference_text(answer, res, f)
        return difference + coverage if difference else missing
    if how == "metric":
        values = answer.get("values") or {}
        label = _inline(answer.get("label"))
        funding = answer.get("funding")
        funding_labels = {
            "savings_used": f.t("动用的原有存款", "Original savings used"),
            "spending": f.t("现金总支出", "Total cash payments"),
            "new_borrowing": f.t("新增借款本金", "New principal borrowed"),
        }
        label = funding_labels.get(funding, label)
        unit = answer.get("unit") or "number"
        measure = any(d["id"] == answer.get("metric") and d["kind"] == "measure"
                      for d in model.get("dimensions") or [])

        def metric_value(value):
            if funding and f.zh and value is not None and 1e4 <= abs(value) < 1e8:
                amount = f"{value / 1e4:.2f}".rstrip("0").rstrip(".")
                return f"{amount} 万{dr.CUR_ZH.get(f.cur, ' ' + f.cur)}"
            if measure or unit not in ("money", "months", "count", "number", "prob"):
                return fmt_measure(unit, value, f)
            return fmt_val(unit, value, f)

        parts = []
        for o in ol:
            v = values.get(o) or {}
            if v.get("p50") is None:
                continue
            mid, lo, hi = (metric_value(v.get(k)) for k in ("p50", "p10", "p90"))
            if v.get("exact"):
                part = f.t(f"{ol[o]}为 {mid}", f"{ol[o]} comes to {mid}")
            elif brief and lo == hi:
                part = f.t(f"{ol[o]}的中位数为 {mid}", f"{ol[o]} has a median of {mid}")
            else:
                part = f.t(f"{ol[o]}的中位数为 {mid}（第 10–90 百分位为 {lo}–{hi}）",
                           f"{ol[o]} has a median of {mid} (10th–90th percentile {lo}–{hi})")
            if not brief and 0 < v.get("share", 1) < 1:
                pct = f.pct(v["share"])
                part += f.t(f"，在提供该指标的模型中，{pct} 的该选项情景有数值",
                            f", with a value in {pct} of the option's lives in the models that report it")
            option_models = v.get("models")
            if not brief and option_models and option_models != n:
                part += f.t(f"，来自 {total} 个模型中的 {option_models} 个",
                            f", using {option_models} of {total} models for this option")
            parts.append(part + stop)
            detail = (answer.get("funding_breakdown") or {}).get(o)
            if detail:
                spend, debt = (metric_value(detail[k]) for k in ("spending", "new_borrowing"))
                parts.append(f.t(f"同一期间，现金总支出中位数为 {spend}，新增借款本金中位数为 {debt}。",
                                 f"In the same period, median cash payments are {spend} and median new principal borrowed is {debt}."))
        if not parts:
            if answer.get("status") == "inconsistent":
                return f.t("各模型对这个固定指标的计算不一致。", "The models disagree on this fixed calculation.")
            if answer.get("scenario_missing") or answer.get("variant_key"):
                return f.t("本次未能按指定的情景计算该指标。", "This run could not compute the metric for the requested scenario.")
            return missing
        lead = f.t(f"本次计算的指标是「{label}」。", f"Measured as {label}. ") if label else ""
        if answer.get("scenario_label"):
            scenario = _inline(answer["scenario_label"])
            lead = f.t(f"在「{scenario}」情景中。", f'Under "{scenario}". ') + lead
        method = (f.t("按月和现金流变动时点归集，先用期间其他现金收入，再用原有存款和借款。按名义现金流计算，投资划拨单列。",
                      " Cash payments are allocated by month and flow date, using other receipts first, then original savings "
                      "and loan proceeds. The calculation uses nominal flows and tracks investment transfers separately.")
                  if funding == "savings_used" else "")
        return lead + f.t("", " ").join(parts) + coverage + (method if not brief else "")
    if how == "threshold":
        points = answer.get("points") or []
        param = answer.get("sweep_param") or model["params"].get(answer.get("param"))
        if len(points) < 2 or not param:
            return missing
        count_basis = answer.get("count_basis")
        label = f.t("要做的是第几次", "the attempt number") if count_basis else param["label"]

        def tested_value(point):
            x = point["x"]
            if count_basis:
                return f.nth(int(x) + (count_basis == "previous"))
            if answer.get("axis_unit") == "days":
                return f.t(f"{x:g} 天", f"{x:g} days")
            return pval(param, x, f)

        low, high = (tested_value(pt) for pt in (points[0], points[-1]))
        changes = [(a, b) for a, b in zip(points, points[1:]) if a["best"] != b["best"]]
        if not changes:
            best = ol[points[0]["best"]]
            return f.t(f"把「{label}」设为 {low} 到 {high} 之间的 {len(points)} 个测试值时，"
                       f"「{best}」的平均综合得分一直领先。翻转点未在测试范围内出现。",
                       f"\"{best}\" has the highest average overall score at all {len(points)} tested values for "
                       f"{label}, from {low} to {high}. The sweep found no reversal in that range.") + coverage
        a, b = changes[0]
        left, right = tested_value(a), tested_value(b)
        text = f.t(f"扫描「{label}」时，第一次换成另一选项领先发生在 {left} 与 {right} 之间。"
                   f"两个测试点分别由「{ol[a['best']]}」和「{ol[b['best']]}」领先。",
                   f"The first lead change in the sweep of {label} is between {left} and {right}. "
                   f"\"{ol[a['best']]}\" leads at the first point and \"{ol[b['best']]}\" at the second.")
        if len(changes) > 1:
            text += f.t(f"整个区间共出现 {len(changes)} 次领先变化。", f" The sweep found {len(changes)} lead changes.")
        return text + coverage
    if how == "what_if":
        base, new = answer.get("base_shares") or {}, answer.get("shares") or {}
        best = ol.get(answer.get("best"))
        if not best or not base or not new:
            return missing
        if res.get("fixed_cash_schedule"):
            return _cash_overview_text(answer.get("cash_overview") or {}, res, f) or missing
        if answer.get("comparison") and answer["comparison"]["criteria"]:
            return _comparison_text(answer["comparison"], res, f)
        parts = [f"{ol[o]} {f.pct(base[o])} → {f.pct(new[o])}" for o in ol if o in base and o in new]
        lead = f.t(f"改动后「{best}」的平均综合得分最高。", f"After the change, \"{best}\" has the highest average overall score. ")
        changed = answer.get("models_changed")
        detail = ""
        if changed and changed < total:
            if answer.get("matched_baseline"):
                detail = f.t(f"前后结果都来自 {total} 个模型中实际应用了改动的 {changed} 个。",
                             f" Both results use the same {changed} of {total} models that applied the change.")
            else:
                detail = f.t(f"这一改动应用到 {total} 个模型中的 {changed} 个，其余沿用原情形。",
                             f" The change applies in {changed} of the {total} models. The others keep their original assumptions.")
        before, after = answer.get("base_medians") or {}, answer.get("medians") or {}
        dims = model.get("dimensions") or []
        dim = next((d for d in dims if d["kind"] == "money"), max(dims, key=lambda d: d["weight"], default=None))
        outcomes = []
        if dim:
            for o, label in ol.items():
                pair = (before.get(o, {}).get(dim["id"]), after.get(o, {}).get(dim["id"]))
                if None not in pair:
                    outcomes.append(f"{label} {fmt_dim(dim, pair[0], f)} → {fmt_dim(dim, pair[1], f)}")
        measured = (f.t(f"{dlabel(dim, f)}的中位数变化为 ", f" Median {dlabel(dim, f)} changes: ")
                    + sep.join(outcomes) + stop) if outcomes else ""
        if brief:
            return (measured or lead) + detail
        return measured + lead + f.t("各选项综合占优的比例为 ", "Share of lives where each option is best: ") + sep.join(parts) + stop + detail
    why = _inline(answer.get("why")) if how == "cannot" else ""
    if brief and why:
        return why
    return missing + f.t("", " ") + why if why else missing


def _reader_answers(res):
    """Keep one actual answer per question and scope. Comparisons are handled once."""
    unique = {}
    for a in res.get("answers") or []:
        if not a.get("q") or a.get("how") == "compare":
            continue
        q = re.sub(r"\s+", "", a["q"]).casefold().strip("。？?！!")
        key = (q, a.get("variant_key") or a.get("variant"), a.get("month"), tuple(a.get("options") or ()))
        old = unique.get(key)
        rank = lambda x: (bool(x.get("request")), x.get("how") != "cannot")
        if old is None or rank(a) > rank(old):
            unique[key] = a
    return list(unique.values())


def _asks_for_numbers(answers):
    return any(a.get("request_kind") in (
        "metric", "spending", "savings_used", "new_borrowing", "income_forgone", "money_difference",
    ) or str(a.get("request_kind", "")).startswith("cash_") for a in answers)


def _norm_q(text):
    return re.sub(r"\s+", "", str(text or "")).casefold().strip("。？?！!")


def _is_hybrid_decision(res, model, answers):
    """True when the user asks a broader trade-off decision alongside numeric subquestions."""
    if res.get("fixed_cash_schedule"):
        return False
    if any(a.get("request_kind") in ("threshold", "ordinal_threshold", "risks", "event") for a in answers):
        return True
    numeric_qs = {_norm_q(a.get("q")) for a in answers if _asks_for_numbers([a])}
    generic_qs = {_norm_q("哪个方案整体更好？"), _norm_q("Which option is better overall?")}
    has_distinct_compare = any(
        a.get("how") == "compare" and a.get("q")
        and _norm_q(a.get("q")) not in generic_qs
        and _norm_q(a.get("q")) not in numeric_qs
        for a in res.get("answers") or []
    )
    has_non_money_dim = any(d.get("kind") == "score" for d in model.get("dimensions") or [])
    return has_distinct_compare and has_non_money_dim


def _unchanged_scenario(variant, model):
    change = variant.get("change") or {}
    params = variant.get("change_params") or model["params"]
    return bool(change) and all((params.get(k) or {}).get("source_kind") == "user"
                                and params[k].get("value") == value for k, value in change.items())


def _answer_variant(answer, res):
    key = answer.get("variant_key") or answer.get("variant")
    return next((v for v in res.get("variants") or [] if key and
                 (key == v.get("key") or key in (v.get("keys") or []))), None)


def _reader_answer(answer, res, model, f, *, focused=False):
    variant = _answer_variant(answer, res)
    if variant and _unchanged_scenario(variant, model):
        return f.t("这次试算沿用了原条件，暂时无法回答改动后的结果。",
                   "This trial used the original inputs, so the requested change still needs to be evaluated.")
    if focused and answer.get("how") == "what_if" and not (
            answer.get("cash_overview") or any(c["dimension"]["kind"] == "measure"
                                             for c in (answer.get("comparison") or {}).get("criteria", []))):
        return f.t("这次试算没有按所问的指标给出结果。",
                   "This trial did not calculate the outcome in the requested terms.")
    return _answer_text(answer, res, model, f, brief=bool(answer.get("request")))


def _g_conclusion(res, model, f, *, answers, headline, focused, framing="") -> str:
    lines = [f"## 1. {f.t('结论', 'Conclusion')}", ""]
    if (res.get("comparison") or {}).get("mode") == "unverified":
        return "\n".join(lines + [headline])
    if framing:
        lines.append(_inline(framing))
        if not focused or answers:
            lines.append("")
    if not focused:
        main = next((a for a in res.get("answers") or [] if a.get("q") and a.get("how") == "compare"), None)
        if main and main.get("q") not in ("哪个方案整体更好？", "Which option is better overall?"):
            lines += [f"**{_inline(main['q'])}**", ""]
        lines.append(headline)
    if answers:
        lines.append("")
    for answer in answers:
        lines += [f"- **{_inline(answer['q'])}** {_reader_answer(answer, res, model, f, focused=focused)}"]
    return "\n".join(lines)


def _g_ensemble(res, f) -> str:
    ol = _olbl(res)
    lines = []
    ens = res.get("ensemble")
    if ens and res.get("comparison"):
        return f.t(f"本次汇总了 {ens['n']} 个独立模型的结果，各模型模拟 {res['sims']:,} 遍。",
                   f"The comparison pools {ens['n']} independently built models with {res['sims']:,} lives each.")
    if ens and ens.get("n", 1) > 1:
        heads = " | ".join(f.t(f"「{o['label']}」最优占比", f"\"{o['label']}\" best in") for o in res["options"])
        lines += [f"### {f.t('各模型的结果', 'Results by model')}", "",
                  f.t(f"同一批检索结果，AI 独立搭了 {ens['n']} 个模型（各自估计数字、决定考虑哪些风险），"
                          f"各模拟 {res['sims']:,} 遍：",
                          f"From the same search results, AI built {ens['n']} models independently (each with its own "
                          f"estimates and choice of risks), {res['sims']:,} lives each:"),
                  "", f"| {f.t('模型', 'Model')} | {f.t('更好的选项', 'Better option')} | {heads} |",
                  "|" + "---|" * (2 + len(res["options"]))]
        for i, m in enumerate(ens["members"]):
            name = f.t("主模型", "Main model") if m.get("primary") else f.t(f"模型 {i + 1}", f"Model {i + 1}")
            cells = " | ".join(f.pct(m["p_best"].get(o["id"], 0.0)) for o in res["options"])
            lines.append(f"| {name} | {ol[m['best']]} | {cells} |")
        pooled = " | ".join(f.pct(res["per_option"][o["id"]]["p_best"]) for o in res["options"])
        lines.append(f"| **{f.t('合并', 'Pooled')}** | **{ol[res['best']]}** | {pooled} |")
    return "\n".join(lines)


def _dim_exhibit(d, res, f):
    conv = f.money_axis if d["kind"] == "money" else (lambda v: round(v, 2))
    unit = {"money": f.money_axis_unit, "score": "/10"}.get(d["kind"], d.get("unit"))
    if d["kind"] == "measure" and unit == "money":
        unit = f.cur
    lower = d.get("better") == "lower"
    order = ((("p90", "差的 10%", "Worst 10%"), ("p50", "中位数", "Median"), ("p10", "好的 10%", "Best 10%"))
             if lower else
             (("p10", "差的 10%", "Worst 10%"), ("p50", "中位数", "Median"), ("p90", "好的 10%", "Best 10%")))
    if d.get("fixed"):
        order = (("p50", "按题设计算", "Calculated from stated inputs"),)
    return _exhibit({
        "type": "grouped_bars",
        "title": dlabel(d, f),
        "unit": unit,
        "categories": [short_label(o["label"], 10) for o in res["options"]],
        "series": [{"name": f.t(n_zh, n_en), "data": [conv(res["per_option"][o["id"]]["dims"][d["id"]][k]) for o in res["options"]]}
                   for k, n_zh, n_en in order]})


def _g_multi_strategy_matrix(res, model, f) -> str:
    """Side-by-side ranking matrix when comparing 3-4 execution strategies from a shared starting point."""
    opts = res.get("options") or []
    if len(opts) < 3 or res.get("fixed_cash_schedule"):
        return ""
    invalid = (res.get("comparison") or {}).get("invalid_dimensions") or []
    dims = [d for d in model.get("dimensions") or [] if d["id"] not in invalid]
    if not dims:
        return ""
    primary = (
        next((d for d in dims if d["kind"] == "money"), None)
        or next((d for d in dims if d["kind"] == "measure"), None)
        or dims[0]
    )
    ranking = res.get("ranking") or [o["id"] for o in opts]
    opt_by_id = {o["id"]: o for o in opts}
    ft_per = (res.get("failure_timeline") or {}).get("per_option") or {}
    missed_vals = ((res.get("cash_overview") or {}).get("cash_first_missed") or {}).get("values") or {}

    lines = [
        f"### {f.t('多策略横向对比矩阵', 'Multi-Strategy Comparison Matrix')}",
        "",
        f.t(
            f"在同一起点与同一批模拟情景下，横向对比全部 {len(opts)} 套执行策略的胜率、核心收益区间与淘汰/缺口风险：",
            f"All {len(opts)} strategies are evaluated from the same starting point across the exact same simulated scenarios:",
        ),
        "",
        f"| {f.t('排名', 'Rank')} | {f.t('策略方案', 'Strategy')} | {f.t('综合胜率', 'Win Share')} | "
        f"{dlabel(primary, f)} ({f.t('中位数 / P10–P90', 'Median / P10–P90')}) | {f.t('风险 / 缺口率', 'Failure / Shortfall')} |",
        "|---|---|---|---|---|",
    ]
    for rank_idx, oid in enumerate(ranking, 1):
        o = opt_by_id.get(oid)
        if not o:
            continue
        po = res["per_option"][oid]
        win_s = f.pct(po["p_best"])
        st = po["dims"][primary["id"]]
        mid_s = fmt_dim(primary, st["p50"], f)
        if st.get("p10") != st.get("p90"):
            rng_s = f"{fmt_dim(primary, st['p10'], f)} – {fmt_dim(primary, st['p90'], f)}"
            val_cell = f.t(f"{mid_s}（{rng_s}）", f"{mid_s} ({rng_s})")
        else:
            val_cell = mid_s
        risk_rate = None
        if oid in ft_per:
            risk_rate = ft_per[oid].get("total_fail_rate")
        elif oid in missed_vals and missed_vals[oid].get("share") is not None:
            risk_rate = missed_vals[oid]["share"]
        elif po.get("switch_rate", 0) > 0:
            risk_rate = po["switch_rate"]
        risk_cell = f.pct(risk_rate) if risk_rate is not None else "—"
        rank_badge = f"#{rank_idx}"
        lines.append(f"| {rank_badge} | {_inline(o['label'])} | {win_s} | {val_cell} | {risk_cell} |")

    if not res.get("comparison"):
        lines += [
            "",
            _exhibit({
                "type": "comparison",
                "title": f.t("多策略综合胜率横向对比", "Win Share Across All Strategies"),
                "unit": "%",
                "series": [
                    {
                        "label": short_label(opt_by_id[oid]["label"], 11),
                        "value": round(res["per_option"][oid]["p_best"] * 100, 1),
                        "primary": oid == res["best"],
                    }
                    for oid in ranking if oid in opt_by_id
                ],
            }),
        ]
    return "\n".join(lines)


def _fmt_attr_param(item: Dict[str, Any], val: float, f: Fmt) -> str:
    return fmt_val(item.get("param_kind") or "number", val, f, item.get("currency"))


def _g_attribution(res, model, f) -> str:
    """Section: Winners vs. Losers attribution (Top 3 success factors, Top 3 failure drivers, watersheds)."""
    attr = res.get("attribution")
    if not attr or res.get("fixed_cash_schedule"):
        return ""
    focus = attr.get("focus_option")
    info = (attr.get("per_option") or {}).get(focus)
    if not info:
        return ""
    succ = info.get("success_factors") or []
    fail = info.get("failure_drivers") or []
    watersheds = info.get("watersheds") or []
    if not succ and not fail and not watersheds:
        return ""

    ol = _olbl(res)
    opt_lbl = _inline(ol.get(focus, focus))
    n_total = info.get("n_total", res.get("sims", 0))
    win_pct = f.pct(info.get("winner_share", 0.0))
    lose_pct = f.pct(info.get("loser_share", 0.0))
    if info.get("split_basis") == "beats_alternatives":
        split_desc = f.t(
            f"在「{opt_lbl}」的 {n_total:,} 条模拟路径中，将胜出路径（占 {win_pct}）与落后路径（占 {lose_pct}）分层对照，量化拉开成败差距的核心变量：",
            f'Across {n_total:,} simulated paths for "{opt_lbl}", splitting winning paths ({win_pct}) from losing paths ({lose_pct}) reveals what separates winners from losers:',
        )
    else:
        split_desc = f.t(
            f"在「{opt_lbl}」的 {n_total:,} 条模拟路径中，将表现最好的前 {win_pct}（胜出组）与最差的后 {lose_pct}（淘汰组）分层对照，量化拉开成败差距的核心变量：",
            f'Across {n_total:,} simulated paths for "{opt_lbl}", comparing the top {win_pct} (Winners) against the bottom {lose_pct} (Losers) shows what drives the gap:',
        )

    lines = [
        f"## 3. {f.t('成败分层归因（Winners vs. Losers）', 'Winners vs. Losers Attribution')}",
        "",
        split_desc,
    ]

    def _factor_row(item: Dict[str, Any], is_success: bool) -> str:
        lbl = _inline(item.get("label") or "")
        if item.get("kind") == "event":
            w_s = f.pct(item["rate_win"])
            l_s = f.pct(item["rate_lose"])
            delta_pp = (item["rate_win"] - item["rate_lose"]) * 100.0
            sign = "+" if delta_pp >= 0 else ""
            impact = f"{sign}{delta_pp:.1f} pp"
            return f"| {lbl} | {w_s} | {l_s} | {impact} |"
        w_s = _fmt_attr_param(item, item["mean_win"], f)
        l_s = _fmt_attr_param(item, item["mean_lose"], f)
        jump_pp = abs(item.get("jump", 0.0)) * 100.0
        dir_txt = (
            f.t("越高越有利", "higher helps") if item.get("effect_size", 0) > 0
            else f.t("越低越有利", "lower helps")
        )
        if not is_success:
            dir_txt = (
                f.t("偏低拖累表现", "lower drags outcome") if item.get("effect_size", 0) > 0
                else f.t("偏高拖累表现", "higher drags outcome")
            )
        impact = f.t(f"{dir_txt}（胜率差 {jump_pp:.1f} pp）", f"{dir_txt} ({jump_pp:.1f} pp swing)") if jump_pp >= 1.0 else dir_txt
        return f"| {lbl} | {w_s} | {l_s} | {impact} |"

    if succ:
        lines += [
            "",
            f"### {f.t('Top 3 成功关键要素', 'Top 3 Success Factors')}",
            "",
            f"| {f.t('关键要素', 'Factor')} | {f.t('胜出路径', 'Winners')} | {f.t('落后路径', 'Losers')} | {f.t('差距 / 影响', 'Gap / Lift')} |",
            "|---|---|---|---|",
        ]
        for item in succ[:3]:
            lines.append(_factor_row(item, True))

    if fail:
        lines += [
            "",
            f"### {f.t('Top 3 失败主导原因', 'Top 3 Failure Drivers')}",
            "",
            f"| {f.t('失败主因', 'Driver')} | {f.t('胜出路径', 'Winners')} | {f.t('落后路径', 'Losers')} | {f.t('差距 / 影响', 'Gap / Drag')} |",
            "|---|---|---|---|",
        ]
        for item in fail[:3]:
            lines.append(_factor_row(item, False))

    if watersheds:
        lines += ["", f"### {f.t('关键分水岭变量', 'Key Watershed Variables')}", ""]
        for ws in watersheds[:2]:
            lbl = _inline(ws.get("label") or "")
            r_from = f.pct(ws["win_rate_from"])
            r_to = f.pct(ws["win_rate_to"])
            if ws.get("kind") == "event":
                if ws.get("favorable_direction") == "occurs":
                    lines.append(f.t(
                        f"- **{lbl}**：该事件发生时胜出率为 {r_to}，未发生时仅为 {r_from}（相差 {ws['jump'] * 100:.1f} 个百分点）。",
                        f"- **{lbl}**: Win rate jumps from {r_from} (absent) to {r_to} (occurs), a {ws['jump'] * 100:.1f} pp shift.",
                    ))
                else:
                    lines.append(f.t(
                        f"- **{lbl}**：若能规避该风险，胜出率可从 {r_from} 提升至 {r_to}（相差 {ws['jump'] * 100:.1f} 个百分点）。",
                        f"- **{lbl}**: Avoiding this risk lifts win rate from {r_from} to {r_to} ({ws['jump'] * 100:.1f} pp shift).",
                    ))
            else:
                v_from = _fmt_attr_param(ws, ws["from_val"], f)
                v_to = _fmt_attr_param(ws, ws["to_val"], f)
                lines.append(f.t(
                    f"- **{lbl}**：当该条件从 {v_from} 改善至 {v_to} 时，胜出率从 {r_from} 跃升至 {r_to}（相差 {ws['jump'] * 100:.1f} 个百分点）。",
                    f"- **{lbl}**: Moving from {v_from} to {v_to} lifts the win rate from {r_from} to {r_to} ({ws['jump'] * 100:.1f} pp shift).",
                ))

    ev_chart = [e for e in (info.get("events") or []) if abs(e.get("diff_pp", 0.0)) >= 0.04][:5]
    if len(ev_chart) >= 2:
        lines += [
            "",
            _exhibit({
                "type": "grouped_bars",
                "title": f.t(f"「{short_label(ol.get(focus, focus), 10)}」胜出 vs 落后路径事件发生率", f'Event Rates: Winners vs. Losers ({short_label(ol.get(focus, focus), 10)})'),
                "unit": "%",
                "categories": [short_label(e["label"], 10) for e in ev_chart],
                "series": [
                    {"name": f.t("胜出路径", "Winners"), "data": [round(e["rate_win"] * 100, 1) for e in ev_chart]},
                    {"name": f.t("落后路径", "Losers"), "data": [round(e["rate_lose"] * 100, 1) for e in ev_chart]},
                ],
            }),
        ]
    return "\n".join(lines)


def _g_failure_timeline(res, model, f) -> str:
    """Section: Phase-by-phase breakdown of when and why paths fail (Death Valley Timeline)."""
    ft = res.get("failure_timeline")
    if not ft or res.get("fixed_cash_schedule"):
        return ""
    focus = ft.get("focus_option")
    info = (ft.get("per_option") or {}).get(focus)
    if not info:
        return ""
    phases = info.get("phases") or []
    active_phases = [p for p in phases if p.get("count", 0) > 0]
    if not active_phases:
        return ""
    ol = _olbl(res)
    opt_lbl = _inline(ol.get(focus, focus))
    tot_pct = f.pct(info.get("total_fail_rate", 0.0))

    lines = [
        f"## 4. {f.t('死亡谷时间线：各阶段淘汰原因拆解', 'Failure Timeline: When and Why Paths Fail')}",
        "",
        f.t(
            f"在「{opt_lbl}」的 {info.get('n_total', 0):,} 条模拟路径中，共有 {tot_pct} 的路径在推演期内触发现金缺口、提前止损或关键风险事件。按时间阶段拆解各阶段淘汰占比及主导诱因如下：",
            f'Across {info.get("n_total", 0):,} simulated paths for "{opt_lbl}", {tot_pct} hit a cash shortfall, early exit, or major adverse shock. Breaking down when and why those failures happen:',
        ),
        "",
        f"| {f.t('时间阶段', 'Phase')} | {f.t('占总路径比例', 'Share of All Paths')} | {f.t('占全部失败比例', 'Share of Failures')} | {f.t('主导淘汰诱因', 'Dominant Failure Drivers')} |",
        "|---|---|---|---|",
    ]
    sep = "；" if f.zh else "; "
    for ph in phases:
        p_lbl = ph["label_zh"] if f.zh else ph["label_en"]
        causes = ph.get("top_causes") or []
        if causes:
            cause_txt = sep.join(
                f"{_inline(c['label_zh'] if f.zh else c['label_en'])} ({f.pct(c['share_in_phase'])})"
                for c in causes[:2]
            )
        else:
            cause_txt = "—"
        lines.append(
            f"| {p_lbl} | {f.pct(ph['share_of_all'])} | {f.pct(ph['share_of_fails'])} | {cause_txt} |"
        )

    lines += [
        "",
        _exhibit({
            "type": "comparison",
            "title": f.t("各阶段失败/淘汰路径占比（死亡谷分布）", "Failure Distribution Across Time Phases"),
            "unit": "%",
            "series": [
                {
                    "label": short_label(ph["label_zh"] if f.zh else ph["label_en"], 11),
                    "value": round(ph["share_of_all"] * 100, 1),
                    "primary": ph["count"] == max(x["count"] for x in phases),
                }
                for ph in phases
            ],
        }),
    ]
    return "\n".join(lines)


def _startup_attribution_section(res: Dict[str, Any], f: Fmt) -> str:
    """Winners vs. Losers + Death Valley Timeline for the repeat_attempt startup template."""
    attr = res.get("attribution")
    ft = res.get("failure_timeline")
    if not attr and not ft:
        return ""
    lines = []
    if attr:
        lines += [
            f"## 8. {f.t('成败分层归因（Winners vs. Losers）', 'Winners vs. Losers Attribution')}",
            "",
            f.t(
                f"在 {attr['n_total']:,} 条模拟人生中，成功跑出的路径占 {f.pct(attr['winner_share'])}，未达标路径占 {f.pct(attr['loser_share'])}。"
                f"成功组的后验单次成功潜力均值 θ 为 {f.pct(attr['theta_win_mean'])}，而未达标组为 {f.pct(attr['theta_lose_mean'])}；"
                f"未达标路径中，有 {f.pct(attr['ran_out_share_of_losers'])} 是因存款提前耗尽而被迫中止。",
                f"Across {attr['n_total']:,} simulated lives, {f.pct(attr['winner_share'])} succeeded and {f.pct(attr['loser_share'])} failed. "
                f"Winners averaged a posterior success rate θ of {f.pct(attr['theta_win_mean'])} vs {f.pct(attr['theta_lose_mean'])} for losers; "
                f"{f.pct(attr['ran_out_share_of_losers'])} of failures ran out of cash before the attempt window ended.",
            ),
        ]
        regimes = attr.get("regimes") or []
        if regimes:
            reg_zh = {"hot": "市场热潮", "normal": "常态市场", "cold": "市场寒冬"}
            reg_en = {"hot": "Hot market", "normal": "Normal market", "cold": "Cold market"}
            lines += [
                "",
                f"| {f.t('市场环境', 'Market Regime')} | {f.t('该环境下成功率', 'Success Rate')} | {f.t('占成功路径', 'Share of Winners')} | {f.t('占失败路径', 'Share of Losers')} |",
                "|---|---|---|---|",
            ]
            for r in regimes:
                nm = reg_zh.get(r["regime"], r["regime"]) if f.zh else reg_en.get(r["regime"], r["regime"])
                lines.append(f"| {nm} | {f.pct(r['success_rate'])} | {f.pct(r['winner_share'])} | {f.pct(r['loser_share'])} |")
    if ft and any(p.get("count", 0) > 0 for p in ft.get("phases") or []):
        phases = ft["phases"]
        lines += [
            "",
            f"## 9. {f.t('死亡谷时间线：各阶段淘汰原因拆解', 'Failure Timeline: When and Why Attempts Fail')}",
            "",
            f"| {f.t('时间阶段', 'Phase')} | {f.t('占总路径比例', 'Share of All Lives')} | {f.t('占全部失败比例', 'Share of Failures')} | {f.t('主导淘汰诱因', 'Dominant Failure Drivers')} |",
            "|---|---|---|---|",
        ]
        sep = "；" if f.zh else "; "
        for ph in phases:
            p_lbl = ph["label_zh"] if f.zh else ph["label_en"]
            causes = ph.get("top_causes") or []
            cause_txt = sep.join(
                f"{_inline(c['label_zh'] if f.zh else c['label_en'])} ({f.pct(c['share_in_phase'])})"
                for c in causes[:2]
            ) if causes else "—"
            lines.append(f"| {p_lbl} | {f.pct(ph['share_of_all'])} | {f.pct(ph['share_of_fails'])} | {cause_txt} |")
    return "\n".join(lines)


def _g_outcomes(res, model, f, *, details=True, include_chart=False) -> str:
    lines = [f"## 2. {f.t('各方案差在哪', 'How the options compare')}", ""]
    H = res["horizon_months"]
    if res.get("fixed_cash_schedule"):
        money = model["dimensions"][0]["id"]
        lines += [f.t(f"按确认的收支计算到第 {H} 月。收支净额包含已排定的应付款，支付能力和实际现金见上方答案。",
                      f"The confirmed schedule is calculated through month {H}. Scheduled balances include all dues; see cash answers above."),
                  "", f"| {f.t('选项', 'Option')} | {f.t('期末收支净额', 'Net scheduled balance')} |", "|---|---|"]
        lines.extend(f"| {o['label']} | {f.money(res['per_option'][o['id']]['dims'][money]['p50'])} |" for o in res["options"])
        return "\n".join(lines)
    n = res.get("sims_total") or res["sims"]
    if details:
        lines.append(f.t(
            f"各方案用同一批假设比较，共模拟 {n:,} 次。下表列出计算到第 {H} 个月时的各项指标。",
            f"All options use the same assumptions across {n:,} simulations. The table lists measures calculated through month {H}."))
    invalid = (res.get("comparison") or {}).get("invalid_dimensions") or []
    dims = [d for d in model["dimensions"] if d["id"] not in invalid]
    if not dims:
        return "\n".join(lines + ["", f.t("本次模型尚未给出一致的可比数值。", "The models did not return comparable values.")])
    # Rows = dimensions, columns = options: the old one-row-per-option layout had
    # 2 columns per dimension (8–10 columns) and overflowed a narrow report panel.
    if details:
        lines += ["", f.t("每格是中位数，括号内约包含 80% 的模拟结果。",
                           "Each cell is the median. The range contains about 80% of simulated outcomes.")]
    elif any(not d.get("fixed") for d in dims):
        lines += [f.t("表里取各方案模拟结果的中间值。", "The table shows the middle value for each simulated outcome.")]
    hdr = f"| {f.t('看什么', 'Measure')} | " + " | ".join(o["label"] for o in res["options"]) + " |"
    lines += ["", hdr, "|" + "---|" * (len(res["options"]) + 1)]
    for d in dims:
        cells = []
        for o in res["options"]:
            x = res["per_option"][o["id"]]["dims"][d["id"]]
            cell = fmt_dim(d, x["p50"], f)
            if details and x["p10"] != x["p90"]:
                lo, hi = fmt_dim(d, x["p10"], f), fmt_dim(d, x["p90"], f)
                cell += f.t(f"（{lo} – {hi}）", f" ({lo} – {hi})")
            cells.append(cell)
        lines.append(f"| {dlabel(d, f)} | " + " | ".join(cells) + " |")
    if not details:
        if include_chart and dims:
            primary = (next((d for d in dims if d["kind"] == "measure"), None)
                       or next((d for d in dims if d["kind"] == "money"), None)
                       or dims[0])
            lines += ["", _dim_exhibit(primary, res, f)]
        return "\n".join(lines)
    if not res.get("comparison"):
        lines.append(f"| {f.t('综合最优的比例', 'Best overall')} | " +
                     " | ".join(f.pct(res["per_option"][o["id"]]["p_best"]) for o in res["options"]) + " |")
    for d in dims:
        lines += ["", _dim_exhibit(d, res, f)]
    if not res.get("comparison"):
        lines += ["", _exhibit({"type": "comparison", "title": f.t("综合最优的比例", "Share of lives where each option is best"),
                                 "unit": "%", "series": [{"label": o["label"], "value": round(res["per_option"][o["id"]]["p_best"] * 100, 1),
                                                          "primary": o["id"] == res["best"]} for o in res["options"]]})]
    return "\n".join(lines)


def _g_costs(res, model, f) -> str:
    if res.get("fixed_cash_schedule"):
        return ""
    ol = _olbl(res)
    lines = [f"## 3. {f.t('每条路要付出什么、会遇到什么', 'What each option costs and risks')}", ""]
    money = next((d for d in model["dimensions"] if d["kind"] == "money"), None)
    comparison = next((a for a in res.get("answers") or [] if a.get("how") == "money_difference" and a.get("values")), None)
    if comparison:
        lines += [_answer_text(comparison, res, model, f), ""]
    elif money and res.get("runner_up") and not res.get("comparison"):
        b, r = res["best"], res["runner_up"]
        mid = money["id"]
        diff = res["per_option"][b]["dims"][mid]["mean"] - res["per_option"][r]["dims"][mid]["mean"]
        lines.append(f.t(f"钱上：「{ol[b]}」比「{ol[r]}」平均{'多' if diff >= 0 else '少'} {f.money(abs(diff))}。",
                         f"Money: \"{ol[b]}\" averages {f.money(abs(diff))} {'more' if diff >= 0 else 'less'} than \"{ol[r]}\"."))
        lines.append("")
    if money and (model.get("holdings") or model.get("cash_return") or model.get("code")) and all(
            "money_parts" in res["per_option"][o["id"]] for o in res["options"]):
        H = res["horizon_months"]
        lines += [f.t(f"第 {H} 个月末的平均净资产由现金、资产和负债组成。",
                      f"Average net worth at month {H} combines cash, assets and debts."),
                  "", f"| {f.t('选项', 'Option')} | {f.t('现金（含收益）', 'Cash (with returns)')} | {f.t('资产', 'Assets')} | "
                      f"{f.t('负债', 'Debts')} | {f.t('合计', 'Net')} |", "|---|---|---|---|---|"]
        for o in res["options"]:
            mp = res["per_option"][o["id"]]["money_parts"]
            lines.append(f"| {o['label']} | {f.money(mp['cash'])} | {f.money(mp['assets'])} | "
                         f"{f.money(-mp['debts']) if mp['debts'] else '—'} | "
                         f"{f.money(mp['cash'] + mp['assets'] - mp['debts'])} |")
        held = [h for h in model.get("holdings") or []]
        if held:
            names = "、".join(h["label"] for h in held) if f.zh else ", ".join(h["label"] for h in held)
            lines += ["", f.t(f"资产和负债：{names}。贷款每月还款和期末剩余欠款由代码按本金、利率、还款额计算。",
                              f"Assets and debts: {names}. Loan payments and the balance left are computed from "
                              f"principal, rate and payment.")]
        lines.append("")
    rows = []
    for o in res["options"]:
        po = res["per_option"][o["id"]]
        for e in model["events"]:
            label = ge.event_display_label(e["id"], e["label"])
            if label and e["id"] in po["event_rates"]:
                if model.get("code") and po["event_rates"][e["id"]] <= 0:
                    continue          # checked on this path but never happens here
                tag = f.t("（之后转向「", " (then switches to \"") + ol.get(e["switch_to"], "") + f.t("」）", "\")") if e.get("switch_to") else ""
                rows.append(f"| {o['label']} | {label}{tag} | {f.pct(po['event_rates'][e['id']])} |")
    if rows:
        lines += [f"| {f.t('选项', 'Option')} | {f.t('事件', 'Event')} | {f.t('发生的比例', 'Happens in')} |",
                  "|---|---|---|", *rows]
    sw = [(o, res["per_option"][o["id"]]["switch_rate"]) for o in res["options"] if res["per_option"][o["id"]]["switch_rate"] > 0.005]
    for o, rate in sw:
        lines += ["", f.t(f"「{o['label']}」这条路上，{f.pct(rate)} 的人生中途放弃、转向了别的选项。",
                          f"On \"{o['label']}\", {f.pct(rate)} of lives give up part-way and switch to another option.")]
    return "\n".join(lines)


def _story_turns(rec, model, f) -> str:
    stories = (rec or {}).get("storylines") or []
    if not stories:
        return ""
    lines = [f"### {f.t('故事线里的关键转折', 'Turning points in the storylines')}", "",
             f.t("以下是故事线中实际记录的模拟事件和当事人的选择。", "These events and choices come from the recorded storylines."), ""]
    money = next((d["id"] for d in model["dimensions"] if d["kind"] == "money"), None)
    for s in stories:
        events = []
        decisions = []
        for rd in s.get("log") or []:
            decision = rd.get("decision") or {}
            choice = decision.get("choice_label") if decision.get("ok") is not False else None
            changed = bool(choice and decisions and choice != decisions[-1][1])
            if choice:
                decisions.append((rd["label"], choice, changed))
            for fact in rd.get("facts") or []:
                if fact.startswith(("选择了", 'chose "')):
                    continue
                switched = "转向「" in fact or "switched to" in fact
                events.append((switched, changed, fact, choice))
        if events:
            _, _, event, choice = max(events, key=lambda row: row[:2])
            detail = _inline(event).rstrip("。.")
            detail += f.t("。", ".")
            if choice:
                choice = _inline(choice)
                detail += f.t(f"当事人当轮选择「{choice}」。", f' The person chose "{choice}" in that round.')
        elif decisions:
            stage, choice, changed = next((d for d in decisions if d[2]), decisions[0])
            stage, choice = _inline(stage), _inline(choice)
            detail = (f.t(f"{stage}，当事人改为「{choice}」。", f'At {stage}, the person changed course to "{choice}".')
                      if changed else
                      f.t(f"{stage}，当事人选择「{choice}」。", f'At {stage}, the person chose "{choice}".'))
        else:
            detail = f.t("已记录的轮次没有可摘出的事件或行动变化。",
                         "The recorded rounds contain no event or change of action to highlight.")
        path = f.t(f"（{_inline(s['path'])}）", f" ({_inline(s['path'])})") if s.get("path") else ""
        end = (s.get("outcome") or {}).get(money)
        if end is not None:
            detail += (f.t(f"这条路径的期末收支净额为 {f.money(end)}。",
                           f" This path ends with a net scheduled balance of {f.money(end)}.")
                       if model.get("fixed_cash_schedule") else
                       f.t(f"这条样本期末的净资产为 {f.money(end)}。",
                           f" This life ends with net worth of {f.money(end)}."))
        lines.append(f"- **{_inline(s['label'])}{path}** {detail}")
    return "\n".join(lines)


def _verification_action(param, f: Fmt) -> str:
    kind, role = param.get("kind"), param.get("role")
    if kind == "money" and role == "income":
        return f.t("用目标岗位的书面薪资区间或录用条件核实这项收入。",
                   "Verify this income against the written pay range or offer for the role.")
    if kind == "money" and role == "asset":
        return f.t("对照实际账户余额或可兑现的价值，核实真正可动用的金额。",
                   "Check the account balance or realizable value to confirm how much is actually available.")
    if kind == "money":
        return f.t("找实际报价或账单，核对金额和付款时点。",
                   "Check a written quote or bill for the amount and payment date.")
    if kind in ("prob", "ratio"):
        return f.t("找与本题条件相近的实际记录，核对这一比例的合理区间。",
                   "Check comparable real cases for the range this rate can plausibly take.")
    if kind == "score":
        return f.t("先试一段时间或对照亲身经历，重新评估这项感受。",
                   "Try it on a small scale or compare it with past experience, then reassess this rating.")
    return f.t("查实际安排或按近期记录核算，再用核实后的数值复算。",
               "Check the actual schedule or recent records and rerun with the confirmed figure.")


def _decision_checks(res, model, f, agents_rec=None) -> List[Dict[str, str]]:
    """Pick real quantities with consequences before drafting how to verify them."""
    checks = []
    seen = set()
    params = model["params"]
    options = _olbl(res)

    def add(label, evidence, action, *, role=False):
        checks.append({"key": str(len(checks) + 1), "label": label, "evidence": evidence,
                       "action": action, "role": role})

    if _cash_limit(res, model, f):
        add(f.t("资金见底后的安排", "The plan if cash runs out"),
            f.t("有模型在资金见底后仍按原路径继续支出。", "Some models keep spending after running out of cash."),
            f.t("核实哪笔开支可以停、收入何时能接上，或能否按明确条件借到钱，再复算受影响的方案。",
                "Confirm which expenses can stop, when income could resume, or what credit is available. Rerun the affected option."))
    else:
        for kind in ("savings_used", "spending"):
            amounts = [(o, v["p50"]) for a in res.get("answers") or [] if a.get("funding") == kind
                       for o, v in (a.get("values") or {}).items() if v.get("p50") is not None and v["p50"] > 0]
            if not amounts:
                continue
            o, value = max(amounts, key=lambda x: x[1])
            amount = f.money(value)
            cost = f.t(f"模拟中，「{options[o]}」动用原有存款的中位数为 {amount}。",
                       f'The median original savings used for "{options[o]}" is {amount}.') if kind == "savings_used" else f.t(
                          f"模拟中，「{options[o]}」现金支出的中位数为 {amount}。",
                          f'The median cash spending for "{options[o]}" is {amount}.')
            add(f.t("可用现金和预算", "Budget and cash on hand"), cost,
                f.t("把已知账单和还没拿到的报价分开列出，核对付款时点和剩余现金能撑多久。",
                    "Separate confirmed bills from estimated costs, then check when payment is due and how long the remaining cash lasts."))
            break

    for v in res.get("variants") or []:
        if len(checks) >= 3:
            break
        if v.get("auto") or _unchanged_scenario(v, model):
            continue
        change_params = v.get("change_params") or params
        for pid, value in (v.get("change") or {}).items():
            if pid in seen or pid not in change_params or len(checks) >= 3:
                continue
            p = change_params[pid]
            seen.add(pid)
            label = p.get("label") or v["label"]
            amount = pval(p, value, f)
            add(label, f.t(f"报告试算了「{v['label']}」，将这项设为 {amount}。",
                           f'The scenario "{v["label"]}" tests this at {amount}.'),
                _verification_action(p, f))

    for a in res.get("answers") or []:
        if len(checks) >= 3:
            break
        if a.get("how") != "threshold" or a.get("request_kind") != "threshold" or len(a.get("points") or []) < 2:
            continue
        pid = a["param"]
        p = a.get("sweep_param") or params.get(pid)
        if p and pid not in seen:
            seen.add(pid)
            add(p["label"], _answer_text(a, res, model, f), _verification_action(p, f))

    for item in (agents_rec or {}).get("verification") or []:
        if len(checks) >= 3:
            break
        add(item["role"], "", item["check"], role=True)

    flips = {x["param"]: x for x in res.get("flips") or []}
    for pid in dict.fromkeys([*flips, *params]):
        if len(checks) >= 3:
            break
        p = params.get(pid)
        if not p or pid in seen or p.get("no_effect") or p.get("used") is False or p["high"] <= p["low"]:
            continue
        if p.get("source_kind") == "user":
            continue
        label = p["label"] if p["label"] != pid else pid.replace("_", " ")
        val = pval(p, p["value"], f)
        region = prange(p, f)
        fl = flips.get(pid) or {}
        if fl.get("flip_at") is not None and res.get("runner_up"):
            at = pval(p, fl["flip_at"], f)
            scope = _sweep_scope(res, fl, f)
            a, b = (options[res[k]] for k in ("best", "runner_up"))
            evidence = f.t(f"{scope}固定这项数值试算时，「{a}」与「{b}」的平均得分在约 {at} 处交叉。",
                           f'Fixing this input in {scope}, the average scores for "{a}" and "{b}" cross near {at}.')
        else:
            evidence = f.t(f"当前采用 {val}，估计区间为 {region}。",
                           f"The current assumption is {val}, with an estimated range of {region}.")
        add(label, evidence, _verification_action(p, f))
    if not checks:
        add(f.t("比较标准", "Decision priorities"),
            f.t("当前结果按建模时确认的比较标准和权重计算。", "The result uses the criteria and weights from setup."),
            f.t("再确认最重要的一项标准。若你的优先顺序变了，用新的权重复算。",
                "Confirm what matters most to you. If your priorities have changed, rerun with the updated weights."))
    return checks


def _g_before_deciding(checks, actions, f) -> str:
    lines = [f"## 4. {f.t('做决定前，先核实什么', 'What to verify before deciding')}", ""]
    for x in checks:
        action = _inline(actions.get(x["key"]) or x["action"])
        lines.append(f"- **{_inline(x['label'])}** {_inline(x['evidence'])}{f.t('', ' ') if x['evidence'] else ''}{action}")
    if not checks:
        lines.append(f.t("如有实际条件变化，更新相关金额、日期或方案，再比较结果。",
                         "If the real conditions change, update the relevant amounts, dates or options and compare again."))
    return "\n".join(lines)


def _g_input_basis_lines(model, f):
    provided = [p for p in model["params"].values()
                if p.get("source_kind") == "user" and p.get("used") is not False and p.get("value") is not None]
    out = []
    for p in provided[:6]:
        if p["kind"] == "money":
            amount_f = Fmt("zh" if f.zh else "en", p.get("currency") or f.cur)
            value = fmt_measure("money", p["value"], amount_f)
        else:
            value = pval(p, p["value"], f)
        out.append(f"- **{_inline(p['label'])}** {value}")
    return out


def _g_input_basis(model, f):
    lines = [f"## 2. {f.t('这次比较用了哪些条件', 'Inputs behind the comparison')}", ""]
    items = _g_input_basis_lines(model, f)
    if not items:
        return "\n".join(lines + [f.t("这次计算采用的数值和假设见附录。",
                                      "The appendix lists the values and assumptions used in this run.")])
    return "\n".join(lines + items)


def _g_readable_conditions(res, model, f, answers, focused):
    lines = [f"## 3. {f.t('关键风险与情景变化', 'Key risks and what could change the decision')}", ""]
    ol = _olbl(res)
    if not res.get("fixed_cash_schedule"):
        # Surface top declared events with non-trivial probability (avoiding raw keys)
        ev_labels = {e["id"]: e["label"] for e in model.get("events") or []
                     if e.get("declared") is not False and e.get("label")}
        risk_rows = []
        for o in res.get("options") or []:
            rates = (res.get("per_option") or {}).get(o["id"], {}).get("event_rates") or {}
            for eid, rate in rates.items():
                if eid in ev_labels and 0.05 <= rate < 0.995:
                    risk_rows.append((rate, o["label"], ev_labels[eid]))
        risk_rows.sort(key=lambda row: row[0], reverse=True)
        seen_ev = set()
        for rate, opt_lbl, ev_lbl in risk_rows:
            if (opt_lbl, ev_lbl) in seen_ev:
                continue
            seen_ev.add((opt_lbl, ev_lbl))
            lines.append(f.t(
                f"- **关键事件：{_inline(ev_lbl)}** 模拟中「{_inline(opt_lbl)}」发生的概率约为 {f.pct(rate)}。",
                f'- **Key event: {_inline(ev_lbl)}** Occurs in about {f.pct(rate)} of simulated lives under "{_inline(opt_lbl)}".',
            ))
            if len(seen_ev) >= 2:
                break
        # Surface downside tail (worst 10%) for the primary uncertain money/measure dimension
        if not focused:
            invalid = (res.get("comparison") or {}).get("invalid_dimensions") or []
            primary = next((d for d in model.get("dimensions") or []
                            if d["id"] not in invalid and d["kind"] in ("money", "measure") and not d.get("fixed")), None)
            if primary:
                tail_key = "p90" if primary.get("better") == "lower" else "p10"
                parts = []
                spread = False
                for o in res.get("options") or []:
                    st = (res.get("per_option") or {}).get(o["id"], {}).get("dims", {}).get(primary["id"])
                    if st and st.get("p10") != st.get("p90"):
                        spread = True
                    if st and st.get(tail_key) is not None:
                        parts.append(f.t(f"「{o['label']}」为 {fmt_dim(primary, st[tail_key], f)}",
                                         f'"{o["label"]}" {fmt_dim(primary, st[tail_key], f)}'))
                if spread and parts:
                    sep = "，" if f.zh else "; "
                    lines.append(f.t(
                        f"- **最差 10% 情景下的{dlabel(primary, f)}** {sep.join(parts)}。",
                        f"- **Worst 10% outcome ({dlabel(primary, f)})** {sep.join(parts)}.",
                    ))
    mentioned = {key for a in answers for key in (a.get("variant"), a.get("variant_key")) if key}
    already_covered = False
    for v in res.get("variants") or []:
        if v.get("auto"):
            continue
        if mentioned.intersection([v.get("key"), *(v.get("keys") or [])]):
            already_covered = True
            continue
        label = _inline(v["label"])
        if _unchanged_scenario(v, model):
            detail = f.t("试算沿用了原条件，无法判断这个变化的影响。",
                         "The trial used the original inputs, so the effect of this change is unknown.")
        elif v.get("comparison") and v["comparison"]["criteria"] and (
                not focused or any(c["dimension"]["kind"] == "measure" for c in v["comparison"]["criteria"])):
            detail = _comparison_text(v["comparison"], res, f)
        elif v.get("cash_overview"):
            detail = _cash_overview_text(v["cash_overview"], res, f)
        elif not focused and v.get("best"):
            best = _inline(ol[v["best"]])
            detail = f.t(f"改动后，按本次比较标准，「{best}」领先。",
                         f'Under the comparison criteria, "{best}" leads after the change.')
        else:
            detail = f.t("这次试算没有算出所问的结果。", "This trial did not calculate the requested outcome.")
        lines.append(f"- **{label}** {detail}")
    has_measure_dim = any(d.get("kind") == "measure" for d in model.get("dimensions") or [])
    if (not focused or has_measure_dim) and not res.get("fixed_cash_schedule") and res.get("runner_up"):
        option = _inline(ol[res["runner_up"]])
        for flip in [x for x in res.get("flips") or [] if x.get("flip_at") is not None][:3]:
            p = model["params"].get(flip["param"])
            if not p:
                continue
            at = pval(p, flip["flip_at"], f)
            up = _shown_up(p, flip["flip_direction"])
            label = _inline(p["label"])
            lines.append(f.t(f"- 「{label}」{'高于' if up else '低于'}约 {at} 时，试算中「{option}」领先。",
                             f'- When {label} is {"above" if up else "below"} about {at}, "{option}" leads in the trial.'))
    if len(lines) == 2:
        if res.get("flips") and not focused:
            lines.append(f.t("在这次试过的区间里，各方案的领先关系没有改变。",
                             "The leading option did not change within the tested ranges."))
        elif already_covered:
            return ""
        else:
            return ""
    return "\n".join(lines)


def _trim_sentences(text: str, max_chars: int = 160) -> str:
    t = _inline(text)
    if len(t) <= max_chars:
        return t
    parts = re.split(r"(?<=[。！？.!?])\s*", t)
    acc = ""
    for p in parts:
        if not p:
            continue
        cand = (acc + (" " if acc and not acc.endswith(("。", "！", "？")) else "") + p).strip()
        if len(cand) <= max_chars or not acc:
            acc = cand
        else:
            break
    return acc if len(acc) <= max_chars + 20 else acc[:max_chars - 1].rstrip("，,；; ") + "…"


def _g_agent_insights(rec, model, f, world_note: str = "") -> str:
    """Concise main-body summary of the real-world friction surfaced by agents."""
    if model.get("fixed_cash_schedule") or not rec:
        return ""
    stories = rec.get("storylines") or []
    if not stories:
        return ""
    lines = [f"## 4. {f.t('推演中的现实摩擦', 'Real-world friction from the simulation')}", ""]
    if world_note:
        lines += [_inline(world_note), ""]
    bullets = []
    for s in stories[:3]:
        path = f.t(f"（{_inline(s['path'])}）", f" ({_inline(s['path'])})") if s.get("path") else ""
        nar_text = _trim_sentences(s.get("narrative") or "", 160)
        if nar_text:
            bullets.append(f"- **{_inline(s['label'])}{path}** {nar_text}")
            continue
        # Fallback to first recorded turning point or decision when no LLM narrative
        detail = ""
        for rd in s.get("log") or []:
            decision = rd.get("decision") or {}
            choice = decision.get("choice_label") if decision.get("ok") is not False else None
            if choice:
                detail = f.t(f"{_inline(rd['label'])}，当事人选择「{_inline(choice)}」。",
                             f'At {_inline(rd["label"])}, the person chose "{_inline(choice)}".')
                break
        if detail:
            bullets.append(f"- **{_inline(s['label'])}{path}** {detail}")
    if not bullets:
        return ""
    lines.extend(bullets)
    return "\n".join(lines)


def short_label(text: str, n: int = 9) -> str:
    """Chart axis labels: long Chinese parameter names overlap under the bars."""
    t = str(text or "")
    return t if len(t) <= n else t[:n - 1] + "…"


def _g_flips(res, model, f) -> str:
    ol = _olbl(res)
    lines = [f"## 4. {f.t('什么情况下结论会反过来', 'What would reverse the conclusion')}", ""]
    run = res.get("runner_up")
    if not run or not res.get("flips"):
        return "\n".join(lines + [f.t("（只有一个选项，或没有可变动的假设。）", "(Only one option, or nothing uncertain to vary.)")])
    b = ol[res["best"]]
    lines.append(f.t(
        f"每次把一个条件固定在指定值，其余仍按各自区间抽样。表里只比较「{b}」和「{ol[run]}」。"
        "翻转点是两者平均综合得分交叉的位置。",
        f'Each sweep holds one input at a fixed value while sampling the others as usual. The table compares "{b}" '
        f'with "{ol[run]}". The crossover is where their average overall scores swap order.'))
    has_share = all("share_low" in x for x in res["flips"])
    lines += ["", f"| {f.t('假设', 'Assumption')} | {f.t('计算范围', 'Models used')} | {f.t('试算区间', 'Tested range')} | "
                  + (f"{f.t(f'取下限时「{b}」更好的占比', f'At low: {b} better in')} | "
                     f"{f.t(f'取上限时「{b}」更好的占比', f'At high: {b} better in')} | " if has_share else
                     f"{f.t('取下限时的领先', 'Lead at low')} | {f.t('取上限时的领先', 'Lead at high')} | ")
                  + f"{f.t('翻转点', 'Flips at')} |", "|---|---|---|---|---|---|"]
    for x in res["flips"][:8]:
        p = model["params"][x["param"]]
        tested = {**p, "low": x.get("low", p["low"]), "high": x.get("high", p["high"])}
        flip = "—"
        if x.get("flip_at") is not None:
            up = _shown_up(p, x["flip_direction"])
            flip = f.t(f"{'高于' if up else '低于'}约 {pval(p, x['flip_at'], f)} 时，「{ol[run]}」平均得分较高",
                       f"{'Above' if up else 'Below'} about {pval(p, x['flip_at'], f)}, \"{ol[run]}\" scores higher on average")
        ends = (f"{f.pct(x['share_low'])} | {f.pct(x['share_high'])}" if has_share
                else f"{x['gap_low']:+.2f} | {x['gap_high']:+.2f}")
        lines.append(f"| {x['label']} | {_sweep_scope(res, x, f)} | {prange(tested, f)} | "
                     f"{ends} | {flip} |")
    top = res["flips"][:6]
    if has_share and len({x.get("models", 1) for x in top}) == 1:
        lines += ["", _exhibit({"type": "grouped_bars",
                                "title": f.t(f"「{b}」领先的情景占比 · {_sweep_scope(res, top[0], f)}",
                                             f'Scenarios where "{b}" leads · {_sweep_scope(res, top[0], f)}'),
                                "unit": "%", "categories": [short_label(x["label"]) for x in top],
                                "series": [{"name": f.t("取下限", "At low"), "data": [round(x["share_low"] * 100, 1) for x in top]},
                                           {"name": f.t("取上限", "At high"), "data": [round(x["share_high"] * 100, 1) for x in top]}]})]
    return "\n".join(lines)


def _sweep_scope(res, flip, f) -> str:
    n = flip.get("models", 1)
    if n > 1:
        return f.t(f"合并 {n} 个模型", f"{n} pooled models")
    if (res.get("ensemble") or {}).get("n", 1) > 1:
        return f.t("主模型", "the main model")
    return f.t("本次模型", "the model")


def _g_variants(res, model, f) -> str:
    ol = _olbl(res)
    vs = res.get("variants") or []
    lines = [f"## 6. {f.t('改一个输入，结果怎么变', 'Change one input')}", ""]
    if not vs:
        return "\n".join(lines + [f.t("（本次没有设置对比项。）", "(No what-ifs requested.)")])
    if res.get("fixed_cash_schedule"):
        lines += [f.t("按同一份固定收支表试算，支付和期末现金结果见结论。",
                      "Each change uses the same fixed schedule. Payment and ending cash results are in the conclusion."), "",
                  f"| {f.t('情形', 'Case')} | {f.t('改了什么', 'Change')} |", "|---|---|"]
        for v in vs:
            params = v.get("change_params") or model["params"]
            change = " · ".join(f"{params[k]['label']} → {pval(params[k], x, f)}" for k, x in v["change"].items())
            lines.append(f"| {v['label']} | {change} |")
        return "\n".join(lines)
    if res.get("comparison"):
        for v in vs:
            if v.get("comparison") and v["comparison"]["criteria"]:
                lines += [f"### {_inline(v['label'])}", "", _comparison_text(v["comparison"], res, f), ""]
        if len(lines) == 2:
            lines.append(f.t("本次没有得到可比较的情景结果。", "This run did not produce comparable scenario results."))
        return "\n".join(lines).strip()
    paired = any(v.get("base_shares") for v in vs)
    lines.append(f.t("每个反事实在同一批参与模型、同一组情景中比较改动前后的结果。",
                     "Each what-if compares before and after using the same participating models and simulated lives.")
                 if paired else
                 f.t("同一个人、同一组随机数，只改一个条件，所以差别完全来自这个条件。",
                     "Same person, same random draws, one input changed — every difference comes from that input."))
    if res.get("variants_auto"):
        lines += ["", f.t("题目里没有指定要对比什么，系统挑了对结果影响最大的两个数字，各往不利于当前结论的方向改一档"
                          "（金额和时长改 30%，概率改 15 个百分点）。",
                          "The question named no what-if, so the two numbers that move the result most were each "
                          "changed one step against the current conclusion (amounts and durations by 30%, odds by 15 points).")]
    ranking = res.get("ranking") or [o["id"] for o in res["options"]]
    shown_ids = ranking[:3] if len(res["options"]) > 3 else [o["id"] for o in res["options"]]
    shown_opts = [o for o in res["options"] if o["id"] in shown_ids]
    lines += ["", f"| {f.t('情形', 'Case')} | {f.t('改了什么', 'Change')} | {f.t('综合更好', 'Comes out ahead')} | "
                  + " | ".join(f"{f.t('综合最优比例', 'Best in')}·{o['label']}" for o in shown_opts) + " |",
              "|---|---|---|" + "---|" * len(shown_opts)]
    base = {o: res["per_option"][o]["p_best"] for o in ol}
    total = (res.get("ensemble") or {}).get("n", 1)
    if not paired:
        lines.append(f"| {f.t('原始情形', 'As given')} | — | {ol[res['best']]} | "
                     + " | ".join(f.pct(base[o["id"]]) for o in shown_opts) + " |")
    reversals = []
    for v in vs:
        params = v.get("change_params") or model["params"]
        ch = ("；" if f.zh else "; ").join(
            f"{params[k]['label']} → {pval(params[k], x, f)}" for k, x in v["change"].items() if k in params)
        label = v["label"]
        n = v.get("models_changed")
        if paired and n and n < total:
            label += f.t(f"（{n}/{total} 个模型）", f" ({n}/{total} models)")
        before = v.get("base_shares") or base
        cells = [f.pct(v["per_option"][o["id"]]["p_best"]) for o in shown_opts]
        if paired:
            cells = [f"{f.pct(before[o['id']])} → {cell}" for o, cell in zip(shown_opts, cells)]
        lines.append(f"| {label} | {ch or '—'} | {ol[v['best']]} | " + " | ".join(cells) + " |")
        if v["best"] != v.get("base_best", res["best"]):
            reversals += ["", f.t(f"「{v['label']}」情形下，「{ol[v['best']]}」变成更好的选择。",
                                  f"Under \"{v['label']}\", \"{ol[v['best']]}\" comes out ahead.")]
    lines.extend(reversals)
    if paired:
        o = res["best"]
        lines += ["", _exhibit({"type": "grouped_bars",
                                "title": f.t(f"「{ol[o]}」在各反事实中综合占优的比例", f"Share of lives where \"{ol[o]}\" is best"),
                                "unit": "%", "categories": [short_label(v["label"]) for v in vs],
                                "series": [
                                    {"name": f.t("改动前", "Before"), "data": [
                                        round((v.get("base_shares") or base)[o] * 100, 1) for v in vs]},
                                    {"name": f.t("改动后", "After"), "data": [
                                        round(v["per_option"][o]["p_best"] * 100, 1) for v in vs]},
                                ]})]
    else:
        lines += ["", _exhibit({"type": "comparison",
                            "title": f.t(f"「{ol[res['best']]}」综合最优的比例", f"Share of lives where \"{ol[res['best']]}\" is best"),
                            "unit": "%", "series": [{"label": f.t("原始情形", "As given"), "value": round(res["per_option"][res["best"]]["p_best"] * 100, 1), "primary": True}]
                            + [{"label": v["label"], "value": round(v["per_option"][res["best"]]["p_best"] * 100, 1)} for v in vs]})]
    return "\n".join(lines)


def _g_assumptions(res, model, f) -> str:
    lines = [f"## 8. {f.t('假设、可信度与方法', 'Assumptions, credibility and method')}", ""]
    lines.append(f.t("🟢 = 你给的或有来源；🟡 = 模型按常识估计；🔴 = 主观评分（0–10），只适合比较相对高低。",
                     "🟢 = stated by you or sourced; 🟡 = model estimate; 🔴 = subjective 0–10 score, for relative comparison only."))
    lines += ["", f"### {f.t('看重什么', 'What the outcome is judged on')}", "",
              f"| {f.t('维度', 'Dimension')} | {f.t('类型', 'Kind')} | {f.t('权重', 'Weight')} |", "|---|---|---|"]
    for d in model["dimensions"]:
        kind = {"money": f.t("钱", "money"), "score": f.t("0–10 评分", "0–10 score"),
                "measure": _inline(d.get("unit") or f.t("原始数值", "raw units"))}[d["kind"]]
        weight = d["weight"] if not res.get("comparison") else "—"
        lines.append(f"| {dlabel(d, f)} | {kind} | {weight} |")
    lines += ["", f"### {f.t('参数', 'Parameters')}", "",
              # value and range share a column: five columns squeezed "🟢 你给的" onto two lines
              f"| {f.t('参数', 'Parameter')} | {f.t('取值（合理区间）', 'Value (range)')} | {f.t('可信度', 'Credibility')} | {f.t('理由', 'Why')} |",
              "|---|---|---|---|"]
    for pid, p in model["params"].items():
        if p.get("no_effect"):
            continue                  # tested: moving it changes no result
        k = p["kind"]
        val = pval(p, p["value"], f)
        before = pval(p, p.get("value_before_agents"), f) if p.get("agent_adjusted") else None
        if before and before != val:          # only when the move shows at display precision
            val = f"{val}" + f.t(f"（agent 前 {before}）", f" (before agents {before})")
        if p["high"] > p["low"]:
            rng = prange(p, f)
            val += f.t(f"（{rng}）", f" ({rng})")       # data_adapter escapes raw HTML, so no <br>
        why = (p.get("rationale") or "").replace("|", "/")
        if p.get("estimated_input"):
            why = f.t("题目没给，估计。", "Not stated; estimated. ") + why
        lines.append(f"| {p['label']} | {val} | {_cred(p, f)} | {why or '—'} |")
    srcs = model.get("sources") or []
    if srcs:
        lines += ["", f"**{f.t('检索来源', 'Sources')}**", ""] + [
            f"{s['n']}. [{_link_text(s['title']) or s['url']}]({s['url'].replace(' ', '%20').replace(')', '%29')})"
            for s in srcs]
    else:
        lines += ["", f.t("本次没有拿到联网检索结果，标 🟡 的假设都是模型估计，请按自己的判断核对。",
                          "No web search results this run; every 🟡 assumption is a model estimate.")]
    try:
        from .decision_model import problem_text
    except ImportError:
        from decision_model import problem_text  # type: ignore
    answered_here = {a["q"] for a in res.get("answers") or [] if a.get("q")}
    all_items = model.get("open_problem_items") or []
    items = [i for i in all_items if i.get("question") not in answered_here]
    if items:
        lang = "zh" if f.zh else "en"
        lines += ["", f"### {f.t('⚠ 自检后仍未修好的问题', '⚠ Problems left after the check')}", "",
                  f.t("下面这些问题自动修正没能解决，涉及它们的结论请谨慎看待：",
                      "Automatic fixing did not resolve these; treat the conclusions they touch with care:")]
        lines += [f"- {problem_text(i, lang)}" for i in items]
    elif not all_items and model.get("open_problems"):
        lines += ["", f.t(f"⚠ 自检后仍有 {len(model['open_problems'])} 处建模问题没有修好，相关结论请谨慎看待。",
                          f"⚠ {len(model['open_problems'])} modelling problems were left after the check; treat the "
                          f"related conclusions with care.")]
    if res.get("fixed_cash_schedule"):
        lines += ["", f"### {f.t('结果怎么算的', 'How the results were calculated')}", "",
                  f.t("按固定起始现金、均摊或一次性应付款和每月收支计算。利息与投资收益为零，改动情景只替换确认的输入。",
                      "The ledger applies fixed opening cash, spread or dated obligations, and monthly cash flows. "
                      "Interest and investment returns are zero. What-ifs replace only their specified inputs.")]
        return "\n".join(lines)
    chk = [(o, res["check"][o["id"]]) for o in res["options"] if res["check"][o["id"]].get("money_mean_analytic") is not None
           and res["check"][o["id"]].get("money_mean_mc") is not None]
    ledger = bool(model.get("holdings") or model.get("cash_return") or model.get("code"))
    ledger_zh = ("钱按期末净资产算：现金 + 持有的资产 − 还欠的债。现金包括所有收支，从到账那个月起按理财收益复利；"
                 "资产按购入价和年涨跌幅计算期末价值；贷款的月供和期末剩余欠款由代码按本金、利率和还款额计算。") if ledger else ""
    ledger_en = ("Money is net worth at the horizon: cash + assets held − debts owed. Cash includes every flow, "
                 "compounding at the return on money kept from the month it lands; assets grow or lose value yearly; "
                 "loan payments and the balance left are computed from principal, rate and payment. ") if ledger else ""
    fx_ids = sorted(set((model.get("fx_links") or {}).values()))
    if fx_ids and ledger:
        rates = "、".join(f"{pval(model['params'][k], model['params'][k]['value'], f)}" for k in fx_ids)
        rates_en = ", ".join(f"{pval(model['params'][k], model['params'][k]['value'], f)}" for k in fx_ids)
        main = {"CNY": "人民币", "RMB": "人民币"}.get(f.cur) or dr.CUR_ZH.get(f.cur, f.cur).strip()
        ledger_zh += (f"其他币种的金额按原币种列出，计入净资产时折算成{main}：汇率（当前假设 {rates}）也在它的区间里抽取，"
                      f"所以汇率变动的风险已算在结果里。")
        ledger_en += (f"Amounts in other currencies are listed as stated and converted into {f.cur} for net worth at an "
                      f"exchange rate drawn from its range (assumed {rates_en}), so currency risk is in the results. ")
    n = (res.get("ensemble") or {}).get("n", 1)
    sims = res["sims"]
    total = res.get("sims_total") or n * sims
    count = f.t(f"本次使用 {n} 套模型，每套模拟 {sims:,} 条情景，共 {total:,} 条。",
                f"This run used {n} {'model' if n == 1 else 'models'} with {sims:,} scenarios per model and {total:,} in total. ")
    compare = res.get("comparison")
    if compare:
        method = f.t("各选项使用同一批情景。客观指标按原始单位计算，主观指标仍用评分表示。",
                     "The options use the same scenarios. Measurable outcomes use their original units, and subjective criteria use scores. ")
        weights = ""
    else:
        method = f.t("每套模型在同一批情景中比较各选项，并按你选择的指标与权重评分。"
                     "「综合占优比例」表示该选项在模拟里得分最高的比例。部分子问题使用的模型数见对应答案。",
                     "Each model compares the options on the same scenarios, using the chosen criteria and weights. "
                     "An option's overall share is the proportion of scenarios where it scores highest. "
                     "Model coverage for individual questions is shown alongside each answer.")
        weights = f.t("综合比较将各指标标准化后按权重相加。", "Overall scores add the standardized criteria using their weights. ")
    lines += ["", f"### {f.t('结果怎么算的', 'How the results were calculated')}", "",
              count + method,
              "", f"### {f.t('查看计算细节', 'Calculation details')}", "",
              f.t(f"随机种子为 {res['seed']}。不确定参数按各自的三角分布抽样，事件按设定概率发生。"
                  f"0–10 评分加入标准差为 1 分的个人差异。{weights}"
                  f"翻转点按试算表注明的模型和范围计算。{ledger_zh}",
                  f"The random seed is {res['seed']}. Uncertain parameters are drawn from triangular distributions and "
                  f"events occur according to their assigned probabilities. Each 0–10 score includes individual variation "
                  f"with a standard deviation of one point. {weights}"
                  f"Sensitivity scans use the models and ranges listed in the results. "
                  f"{ledger_en}")]
    if chk:
        lines += ["", f.t("核对：", "Check: ") + ("；" if f.zh else "; ").join(
            f.t(f"「{o['label']}」钱的平均值 模拟 {f.money(c['money_mean_mc'])} / 公式 {f.money(c['money_mean_analytic'])}",
                f"\"{o['label']}\" mean money simulated {f.money(c['money_mean_mc'])} / closed form {f.money(c['money_mean_analytic'])}")
            for o, c in chk)]
    return "\n".join(lines)


# ──────────────────────────────────────────────────────────────── LLM ──

def _nar_sys(lang: str) -> str:
    language = "Simplified Chinese" if lang == "zh" else "English"
    return (
        "You write short prose for a personal decision report. All numbers are already "
        "computed and given in FACTS. HARD RULE: only use numbers that appear verbatim in "
        "FACTS; never compute or invent a figure. Describe what the simulation shows. "
        "For decision_checks, describe only how to verify the named uncertainty using a concrete "
        "real-world check. Do not make a recommendation, introduce another option, or add numbers "
        "to these verification steps. Use the corresponding check keys, or return {} when absent.\n"
        "Return ONLY this JSON object:\n"
        "{\n"
        '  "framing": "2-3 concise sentences explaining the core trade-off behind the conclusion in plain language (what each option gains or risks)",\n'
        '  "stories": {"<storyline key>": "3-4 sentences, second person, retelling that storyline from its rounds and what the people said"},\n'
        '  "world_note": "1-2 sentences on which people/organisations matter most and why",\n'
        '  "checks": {"<decision check key>": "one short sentence on exactly what to ask, measure, or look up"}\n'
        "}\n"
        f"Write in {language}. No prose outside the JSON."
    )


def _narrative(facts: Dict[str, Any], lang: str, complete_fn: Optional[CompleteFn]) -> Dict[str, Any]:
    out = {"framing": "", "stories": {}, "world_note": "", "checks": {}, "audit": {"retried": False, "stripped": []}}
    if complete_fn is None:
        return out
    blob = json.dumps(facts, ensure_ascii=False)
    allowed = set(dr._numbers(blob))
    user = "FACTS:\n" + json.dumps(facts, ensure_ascii=False, indent=1) + "\n\nOutput the JSON object."
    obj = None
    for attempt in range(2):
        try:
            m = dr._JSON_RE.search(complete_fn(_nar_sys(lang), user) or "")
            obj = json.loads(m.group(0)) if m else None
        except Exception:  # noqa: BLE001
            obj = None
        if not isinstance(obj, dict):
            continue
        stories = obj.get("stories") if isinstance(obj.get("stories"), dict) else {}
        texts = [str(obj.get("framing") or ""), str(obj.get("world_note") or "")] + [str(v or "") for v in stories.values()]
        bad = sorted({b for t in texts for b in dr._bad_numbers(t, allowed)})
        if not bad or attempt == 1:
            break
        out["audit"]["retried"] = True
        user += (f"\n\nYour previous answer used numbers not in FACTS: {', '.join(bad)}. "
                 "Rewrite using only numbers from FACTS (or none).")
    if not isinstance(obj, dict):
        return out

    def _clean(t: Any) -> str:
        t = str(t or "").strip()
        bad = dr._bad_numbers(t, allowed)
        if bad:
            out["audit"]["stripped"].extend(bad)
            t = dr._strip_bad_sentences(t, allowed)
        return t
    out["framing"] = _clean(obj.get("framing"))
    out["world_note"] = _clean(obj.get("world_note"))
    st = obj.get("stories") if isinstance(obj.get("stories"), dict) else {}
    out["stories"] = {str(k): _clean(v) for k, v in st.items()}
    checks = obj.get("checks")
    if isinstance(checks, dict):
        for c in facts.get("decision_checks") or []:
            key = c["key"]
            text = checks.get(key)
            if isinstance(text, str) and len(text) <= 220 and not dr._numbers(text):
                out["checks"][key] = text.strip()
    return out


def _story_digest(rec: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for s in (rec or {}).get("storylines") or []:
        rounds = []
        for rd in s.get("log") or []:
            rounds.append({"stage": rd["label"], "facts": rd.get("facts"),
                           "reactions": [f"{x['name']}: {x['choice_label']} — {x['say']}" for x in rd.get("responses") or []][:5],
                           "decision": (rd.get("decision") or {}).get("choice_label")})
        out.append({"key": s["key"], "label": s["label"], "rounds": rounds})
    return out


# ───────────────────────────────────────────────────────────── assemble ──

def _llm(complete_fn, use_llm):
    if not use_llm:
        return None
    if complete_fn is not None:
        return complete_fn
    try:
        from ..llm_adapter import complete as _c  # type: ignore
        return lambda s, u: _c(s, u, temperature=0.5, max_tokens=3000)  # noqa: E731
    except ImportError:
        return None


def _subsection(md: str) -> str:
    return re.sub(r"^(#{2,5}) (?:\d+\. )?", r"\1# ", md, flags=re.M)


def build_generic_report(question: str, intake: Dict[str, Any], world: Dict[str, Any],
                         assm_info: Dict[str, Any], agents_rec: Optional[Dict[str, Any]],
                         res: Dict[str, Any], complete_fn: Optional[CompleteFn] = None,
                         use_llm: bool = True) -> Dict[str, Any]:
    model = assm_info["model"]
    model["thin"] = bool(intake.get("thin"))
    lang = intake.get("lang") or "en"
    f = Fmt(lang, model.get("currency") or "USD")
    ol = _olbl(res)
    answers = _reader_answers(res)
    focused = _asks_for_numbers(answers) and not _is_hybrid_decision(res, model, answers)
    unverified = (res.get("comparison") or {}).get("mode") == "unverified"
    checks = _decision_checks(res, model, f, agents_rec)
    if focused:
        main = next(a for a in answers if _asks_for_numbers([a]))
        concl = conclusion_generic(res, model, f) if unverified else _reader_answer(main, res, model, f, focused=True)
        missing = unverified or any(a.get("how") == "cannot" or
                      (_asks_for_numbers([a]) and (not a.get("values") or _unchanged_scenario(
                          _answer_variant(a, res) or {}, model))) for a in answers)
        if missing:
            checks = [{"key": "0", "label": f.t("先补算缺失的结果", "Calculate the missing results"),
                       "evidence": "", "role": False,
                       "action": f.t("按题目给定的期间和条件重新核算，再用同一口径比较各方案。",
                                     "Use the period and conditions in the question, then compare the options on the same basis.")},
                      *checks[:3]]
    else:
        concl = conclusion_generic(res, model, f)
    facts = {
        "decision": intake.get("summary"), "conclusion": concl,
        "options": {o["label"]: {dlabel(d, f): {"median": fmt_dim(d, res["per_option"][o["id"]]["dims"][d["id"]]["p50"], f),
                                              "best_share": f.pct(res["per_option"][o["id"]]["dims"][d["id"]]["p_best"])}
                                  for d in model["dimensions"] if d["id"] not in (
                                      (res.get("comparison") or {}).get("invalid_dimensions") or [])}
                    for o in res["options"]},
        **({"overall_best_share": {ol[o]: f.pct(res["per_option"][o]["p_best"]) for o in ol}}
           if not res.get("comparison") else {}),
        "storylines": _story_digest(agents_rec),
        "decision_checks": [{k: c[k] for k in ("key", "label", "evidence")} for c in checks if not c["role"]],
        "world": {"summary": world.get("summary"),
                  "nodes": [f"{n['name']}: {n.get('role', '')}" for n in world.get("nodes", [])]},
    }
    nar = _narrative(facts, lang, _llm(complete_fn, use_llm))
    if agents_rec:
        for s in agents_rec.get("storylines") or []:
            s["narrative"] = nar["stories"].get(s["key"]) or ""

    def pfmt(pid, v):
        p = model["params"].get(pid) or {}
        return pval(p, v, f)

    def prng(pid, lo, hi):
        return prange({**(model["params"].get(pid) or {}), "low": lo, "high": hi}, f)

    title = f.t("个人决策推演：", "Personal decision: ") + " vs ".join(o["label"] for o in res["options"])
    appendix = [
        f"## {f.t('附录', 'Appendix')}",
        _subsection(_g_outcomes(res, model, f)),
        _subsection(_g_costs(res, model, f)),
        _story_turns(agents_rec, model, f),
        _subsection(_g_flips(res, model, f)) if res.get("flips") else "",
        _subsection(_g_variants(res, model, f)) if res.get("variants") else "",
        _g_ensemble(res, f),
        _subsection(agents_section(agents_rec, f, pfmt, prng)) if agents_rec else "",
        _subsection(dr._sec_world(world, f, nar["world_note"])),
        _subsection(_g_assumptions(res, model, f)),
    ]
    invalid_dims = (res.get("comparison") or {}).get("invalid_dimensions") or []
    valid_dims = [d for d in model["dimensions"] if d["id"] not in invalid_dims]
    has_direct_comparison = not unverified and (
        bool(res.get("fixed_cash_schedule")) or any(d.get("kind") == "measure" for d in valid_dims)
    )
    if focused and not has_direct_comparison:
        sec2 = _g_input_basis(model, f)
    else:
        sec2 = _g_outcomes(res, model, f, details=False, include_chart=True)
        if not focused and len(res.get("options") or []) >= 3:
            matrix_md = _g_multi_strategy_matrix(res, model, f)
            if matrix_md:
                sec2 += "\n\n" + matrix_md
        if focused:
            basis_items = _g_input_basis_lines(model, f)
            if basis_items:
                sec2 += "\n\n" + f.t("**本次比较使用的条件：**", "**Inputs used:**") + "\n\n" + "\n".join(basis_items)
    attr_sec = "" if (focused or unverified) else _g_attribution(res, model, f)
    ft_sec = "" if (focused or unverified) else _g_failure_timeline(res, model, f)
    parts = [
        _g_conclusion(res, model, f, answers=answers, headline=concl, focused=focused, framing=nar["framing"]),
        sec2,
        attr_sec,
        ft_sec,
        _g_readable_conditions(res, model, f, answers, focused),
        _g_agent_insights(agents_rec, model, f, world_note=nar["world_note"]),
        _g_before_deciding(checks, nar["checks"], f),
        *appendix,
    ]
    md = fix_md(dr.protect_cjk_quotes(_renumber(f"# {title}\n\n" + "\n\n".join(p for p in parts if p) + "\n")))
    return {"title": title, "summary": concl, "markdown": md, "narrative_audit": nar["audit"]}


def build_startup_report(question: str, intake: Dict[str, Any], world: Dict[str, Any],
                         assm_info: Dict[str, Any], agents_rec: Optional[Dict[str, Any]],
                         res: Dict[str, Any], complete_fn: Optional[CompleteFn] = None,
                         use_llm: bool = True) -> Dict[str, Any]:
    prof = intake["profile_info"]
    rep = dr.build_report(question, prof, world, assm_info, res, complete_fn=_llm(complete_fn, use_llm),
                          use_llm=use_llm)
    f = Fmt(prof.get("lang") or "en", res["profile"].get("currency") or "USD")
    md = rep["markdown"]
    extra_sections = []
    attr_block = _startup_attribution_section(res, f)
    if attr_block:
        extra_sections.append(attr_block)
    if agents_rec:
        if use_llm:
            facts = {"decision": prof.get("summary"), "conclusion": rep["summary"],
                     "storylines": _story_digest(agents_rec)}
            nar = _narrative(facts, prof.get("lang") or "en", _llm(complete_fn, use_llm))
            for s in agents_rec.get("storylines") or []:
                s["narrative"] = nar["stories"].get(s["key"]) or ""
            rep["narrative_audit"]["agents"] = nar["audit"]
        extra_sections.append(agents_section(agents_rec, f, lambda pid, v: dr._fmt_param(pid, v, f)))
    if not extra_sections:
        rep["markdown"] = fix_md(md)
        return rep
    insert = "\n\n".join(extra_sections)
    anchor = re.search(r"^## 7\. ", md, flags=re.M)
    md = (md[:anchor.start()] + insert + "\n\n" + md[anchor.start():]) if anchor else (md + "\n\n" + insert)
    rep["markdown"] = fix_md(dr.protect_cjk_quotes(_renumber(md)))
    return rep


def build_any_report(question: str, intake: Dict[str, Any], world: Dict[str, Any],
                     assm_info: Dict[str, Any], agents_rec: Optional[Dict[str, Any]],
                     res: Dict[str, Any], complete_fn: Optional[CompleteFn] = None,
                     use_llm: bool = True) -> Dict[str, Any]:
    if intake["template"] == "experiment":
        try:
            from . import experiment_engine as _ee
        except ImportError:
            import experiment_engine as _ee  # type: ignore
        return _ee.build_experiment_report(question, intake, world, assm_info.get("plan") or {}, agents_rec, res, complete_fn)
    if intake["template"] == "survey":
        try:
            from . import survey_engine as _se
        except ImportError:
            import survey_engine as _se  # type: ignore
        return _se.build_survey_report(question, intake, world, assm_info.get("plan") or {}, agents_rec, res, complete_fn)
    if intake["template"] == "sandbox":
        try:
            from . import sandbox_engine as _sb
        except ImportError:
            import sandbox_engine as _sb  # type: ignore
        return _sb.build_sandbox_report(question, intake, world, assm_info.get("plan") or {}, agents_rec, res, complete_fn)
    if intake["template"] == "repeat_attempt":
        return build_startup_report(question, intake, world, assm_info, agents_rec, res, complete_fn, use_llm)
    return build_generic_report(question, intake, world, assm_info, agents_rec, res, complete_fn, use_llm)
