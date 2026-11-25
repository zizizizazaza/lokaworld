"""
decision_report.py — the personal decision report.

Numbers first, words second. Every figure in the report is formatted here from
the engine's output; the LLM only writes the connective prose and the three
representative-life stories, and what it writes is checked against the set of
numbers this module already printed. A number the model made up is caught,
retried once, and finally cut out sentence by sentence.

Charts use exhibit types the frontend already renders
([[exhibit]]{json}[[/exhibit]] → comparison / grouped_bars / timeseries), so the
report displays in the existing report view with no frontend change.
"""

from __future__ import annotations

import json
import math
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

CompleteFn = Callable[[str, str], str]
_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


# ───────────────────────────────────────────────────────────── formatting ──

# How an amount reads in each currency. Chinese uses the name after the number
# (3 万港币); English a symbol where it is unambiguous, else the code (HK$ is
# common enough to keep).
CUR_ZH = {"USD": "美元", "CNY": "元", "RMB": "元", "HKD": "港币", "EUR": "欧元", "GBP": "英镑", "JPY": "日元",
          "SGD": "新加坡元", "AUD": "澳元", "CAD": "加元", "KRW": "韩元", "TWD": "新台币", "MOP": "澳门元",
          "THB": "泰铢", "CHF": "瑞士法郎", "AED": "迪拉姆", "MYR": "林吉特", "NZD": "新西兰元"}
CUR_SYM = {"USD": "$", "CNY": "¥", "RMB": "¥", "EUR": "€", "GBP": "£", "HKD": "HK$", "JPY": "JP¥",
           "SGD": "S$", "AUD": "A$", "CAD": "C$"}


class Fmt:
    def __init__(self, lang: str, currency: str = "USD"):
        self.zh = lang == "zh"
        self.cur = (currency or "USD").upper()

    def t(self, zh: str, en: str) -> str:
        return zh if self.zh else en

    def money(self, x: Optional[float]) -> str:
        if x is None or not math.isfinite(x):
            return "—"
        neg = "-" if x < 0 else ""
        a = abs(x)
        if self.zh:
            unit = CUR_ZH.get(self.cur, " " + self.cur)
            if a >= 1e8:
                s = f"{a / 1e8:.2f}".rstrip("0").rstrip(".") + " 亿"
            elif a >= 1e4:
                s = f"{a / 1e4:.1f}".rstrip("0").rstrip(".") + " 万"
            else:
                s = f"{a:,.0f} "
            return f"{neg}{s}{unit}"
        sym = CUR_SYM.get(self.cur)
        if a >= 1e6:
            s = f"{a / 1e6:.2f}".rstrip("0").rstrip(".") + "M"
        else:
            s = f"{a:,.0f}"
        return f"{neg}{sym}{s}" if sym else f"{neg}{s} {self.cur}"

    def money_axis(self, x: float) -> float:
        """Value in the chart unit (万 for zh, thousands for en), 1 decimal."""
        return round(x / 1e4, 1) if self.zh else round(x / 1e3, 1)

    @property
    def money_axis_unit(self) -> str:
        if self.zh:
            return "万" + CUR_ZH.get(self.cur, " " + self.cur).strip()
        return {"USD": "$K"}.get(self.cur, f"K {self.cur}")

    def pct(self, p: Optional[float]) -> str:
        if p is None:
            return "—"
        v = p * 100
        return f"{v:.1f}%" if v < 99.95 else "100%"

    def months(self, m: Optional[float]) -> str:
        if m is None or not math.isfinite(m):
            return self.t("不受限", "unlimited")
        m = float(m)
        s = f"{m:.1f}".rstrip("0").rstrip(".")
        return self.t(f"{s} 个月", f"{s} months")

    def nth(self, n: int) -> str:
        return self.t(f"第 {n} 次", f"attempt {n}")


def _exhibit(spec: Dict[str, Any]) -> str:
    return "[[exhibit]]" + json.dumps(spec, ensure_ascii=False) + "[[/exhibit]]"


# ─────────────────────────────────────────────────────────── conclusions ──

def conclusion_sentence(res: Dict[str, Any], f: Fmt) -> str:
    led = res["ledger"]
    first = led[0]["attempt"] if led else res["profile"]["prior_failures"] + 1
    stop = res["stop_after"]
    last = res.get("ledger_max_attempt") or first
    head = res["headline"]
    if stop is None:
        be = led[0]["breakeven_mean_success_value"] if led else None
        return f.t(
            f"在这些假设下，{f.nth(first)}就已经不如接工作：继续做的 {res['profile']['horizon_years']} 年期望净资产"
            f"比接工作少 {f.money(-head['ev_gap'])}。要让{f.nth(first)}值得，一次成功平均要带来至少 "
            f"{f.money(be)}，而当前假设下一次成功平均只值 {f.money(head['mean_success_value'])}。",
            f"Under these assumptions, {f.nth(first)} already loses to the job: over "
            f"{res['profile']['horizon_years']} years, trying leaves expected net worth "
            f"{f.money(-head['ev_gap'])} below taking the offer. For {f.nth(first)} to pay, a success would "
            f"have to be worth at least {f.money(be)} on average; the assumptions put it at "
            f"{f.money(head['mean_success_value'])}.")
    if stop >= last:
        return f.t(
            f"在这些假设下，一直到{f.nth(last)}，继续的期望收益都还高于接工作（更多次没有计算）。",
            f"Under these assumptions, trying still beats the job in expectation through "
            f"{f.nth(last)} (later attempts not computed).")
    return f.t(
        f"在这些假设下，试到{f.nth(stop)}为止，继续的期望收益仍高于接工作；从{f.nth(stop + 1)}起，"
        f"继续的收益低于接工作。",
        f"Under these assumptions, trying beats the job in expectation up to {f.nth(stop)}; from "
        f"{f.nth(stop + 1)} on, continuing is worth less than taking the job.")


# ───────────────────────────────────────────────────────────── sections ──

def _sec_conclusion(res, f, framing: str) -> str:
    head = res["headline"]
    first = res["ledger"][0]["attempt"] if res["ledger"] else "?"
    lines = [f"## 1. {f.t('结论', 'Conclusion')}", "", f"**{conclusion_sentence(res, f)}**", ""]
    bullets = [
        f.t(f"前 {res['profile']['prior_failures']} 次都没成的人，{f.nth(first)}做成的比例约 "
            f"**{f.pct(head['p_success_mc'])}**（{head['sims']:,} 遍模拟；公式解 {f.pct(head['p_success_analytic'])}）。",
            f"Among people whose first {res['profile']['prior_failures']} attempts all failed, "
            f"{f.nth(first)} works in about **{f.pct(head['p_success_mc'])}** of {head['sims']:,} simulated "
            f"lives (closed form: {f.pct(head['p_success_analytic'])})."),
        f.t(f"存款能撑 **{f.months(res['runway_months'])}**，计划做 {f.months(res['profile']['attempt_months'])}。",
            f"Savings cover **{f.months(res['runway_months'])}** of a planned "
            f"{f.months(res['profile']['attempt_months'])}."),
        f.t(f"只有 **{f.pct(head['p_try_beats_job'])}** 的人生，{res['profile']['horizon_years']} 年后比接工作更富。",
            f"Only **{f.pct(head['p_try_beats_job'])}** of lives end the {res['profile']['horizon_years']} "
            f"years richer than taking the job."),
    ]
    if res["outcome_mix"]["ran_out"] > 0.005:
        bullets.insert(2, f.t(
            f"**{f.pct(res['outcome_mix']['ran_out'])}** 的人生在钱烧完时被迫停下——不是项目被证伪，是没钱继续。",
            f"In **{f.pct(res['outcome_mix']['ran_out'])}** of lives the money runs out first — the attempt "
            f"stops for lack of runway, not because it was proven wrong."))
    lines += [f"- {b}" for b in bullets]
    if framing:
        lines += ["", framing]
    lines += ["", f.t("> 这是在明确假设下的模拟，不是预测；假设见第 8 节，改任何一个都会改变结论。",
                      "> This is a simulation under stated assumptions, not a forecast; the assumptions are in "
                      "section 8 and changing any of them changes the conclusion.")]
    return "\n".join(lines)


def _sec_odds(res, f) -> str:
    head = res["headline"]
    mix = res["outcome_mix"]
    first = res["ledger"][0]["attempt"] if res["ledger"] else "?"
    lo, hi = head["p_success_ci95"]
    lines = [f"## 2. {f.t(f'{f.nth(first)}做成的那几遍占多少', f'How often {f.nth(first)} works')}", ""]
    lines.append(f.t(
        f"模拟把这个人放进 {head['sims']:,} 遍平行人生。每一遍先抽一个“真实成功率”：从同类创业者的基准出发，"
        f"再用“已经失败 {res['profile']['prior_failures']} 次”往下修正（修正后平均 {f.pct(head['posterior_theta_mean'])}），"
        f"再抽一个市场冷热，然后看这一次能不能在钱烧完之前做成。",
        f"The model puts this person into {head['sims']:,} parallel lives. Each life draws a 'true' success "
        f"rate — start from the base rate for founders like this, then revise it down for "
        f"{res['profile']['prior_failures']} straight failures (revised mean "
        f"{f.pct(head['posterior_theta_mean'])}) — draws a hot or cold market, and checks whether the "
        f"attempt works before the money runs out."))
    lines += ["",
              f"| {f.t('结局', 'Outcome')} | {f.t('占比', 'Share')} |", "|---|---|",
              f"| {f.t('做成了', 'Worked')} | {f.pct(mix['success'])} |",
              f"| {f.t('钱烧完被迫停下', 'Ran out of money')} | {f.pct(mix['ran_out'])} |",
              f"| {f.t('做满仍没成', 'Ran full term, failed')} | {f.pct(mix['failed_full_term'])} |",
              "",
              f.t(f"成功比例的 95% 区间：{f.pct(lo)}–{f.pct(hi)}。按公式直接算是 {f.pct(head['p_success_analytic'])}，"
                  f"和模拟相差 {f.pct(res['method']['check']['abs_diff'])}，说明模拟本身没有算错。",
                  f"95% interval for the success share: {f.pct(lo)}–{f.pct(hi)}. The closed-form value is "
                  f"{f.pct(head['p_success_analytic'])}, {f.pct(res['method']['check']['abs_diff'])} from the "
                  f"simulation — a check that the simulation itself is right."),
              "",
              _exhibit({"type": "comparison", "title": f.t(f"{f.nth(first)}的结局分布", f"Outcomes of {f.nth(first)}"),
                        "unit": "%", "source": f.t(f"{head['sims']:,} 遍模拟", f"{head['sims']:,} simulated lives"),
                        "series": [
                            {"label": f.t("做成了", "Worked"), "value": round(mix["success"] * 100, 1), "primary": True},
                            {"label": f.t("钱烧完被迫停下", "Ran out of money"), "value": round(mix["ran_out"] * 100, 1)},
                            {"label": f.t("做满仍没成", "Ran full term, failed"), "value": round(mix["failed_full_term"] * 100, 1)},
                        ]})]
    return "\n".join(lines)


def _sec_cost(res, f) -> str:
    led = res["ledger"]
    p = res["profile"]
    lines = [f"## 3. {f.t('每多试一次要付出什么', 'What each extra attempt costs')}", ""]
    if not led:
        return "\n".join(lines + [f.t("（无数据）", "(no data)")])
    r0 = led[0]
    lines.append(f.t(
        f"如果这一次没成，代价是两笔：一是做的这段时间的生活开支（每月 {f.money(p['monthly_burn'])}，"
        f"最多花到存款见底）；二是这段时间加上之后找工作的约 {f.months(r0['months_out_of_work_if_fail'])}里没拿到的工资。"
        f"重新上班后，年薪按假设比原来那条路少 {f.money(r0['yearly_pay_gap_after_rehire'])}。",
        f"A failed attempt costs two things: living costs while building ({f.money(p['monthly_burn'])} a month, "
        f"until savings hit zero), and the salary not earned over that time plus the job search — about "
        f"{f.months(r0['months_out_of_work_if_fail'])} in all. Once re-hired, pay runs "
        f"{f.money(r0['yearly_pay_gap_after_rehire'])} a year below the offer path."))
    lines += ["", f"| {f.t('第几次', 'Attempt')} | {f.t('烧掉的存款', 'Savings burned')} | "
                  f"{f.t('少拿的工资', 'Salary forgone')} | {f.t('累计烧掉现金', 'Cumulative cash burned')} | "
                  f"{f.t('累计少拿工资', 'Cumulative salary forgone')} |", "|---|---|---|---|---|"]
    for r in led:
        lines.append(f"| {r['attempt']} | {f.money(r['savings_burned_if_fail'])} | {f.money(r['forgone_salary_if_fail'])} | "
                     f"{f.money(r['cumulative_cash_burned'])} | {f.money(r['cumulative_forgone_salary'])} |")
    lines += ["", f.t("表里每一次都假设这个人在两次之间重新攒回了同样的存款、并且还能拿到同样的录用——否则第二次之后连开始的钱都没有。",
                      "Each row assumes the person rebuilt the same savings between attempts and could still get the "
                      "same offer — otherwise there is no money to start the next one."), "",
              _exhibit({"type": "grouped_bars",
                        "title": f.t("每多试一次的累计代价（若都没成）", "Cumulative cost if every attempt fails"),
                        "unit": f.money_axis_unit,
                        "categories": [f.nth(r["attempt"]) for r in led],
                        "series": [
                            {"name": f.t("累计少拿工资", "Salary forgone"),
                             "data": [f.money_axis(r["cumulative_forgone_salary"]) for r in led]},
                            {"name": f.t("累计烧掉现金", "Cash burned"),
                             "data": [f.money_axis(r["cumulative_cash_burned"]) for r in led]},
                        ]})]
    return "\n".join(lines)


def _sec_threshold(res, f) -> str:
    led = res["ledger"]
    head = res["headline"]
    p = res["profile"]
    hist = res["histogram"]
    lines = [f"## 4. {f.t('试到第几次就该停', 'When to stop')}", ""]
    lines.append(f.t(
        f"比较的是 {p['horizon_years']} 年后的净资产：继续做（没成就回去上班）对比现在就接工作。接工作那条路的结果是固定的 "
        f"{f.money(head['ev_job'])}。",
        f"The comparison is net worth after {p['horizon_years']} years: try (and go back to work if it fails) "
        f"versus take the job now. The job path ends at a fixed {f.money(head['ev_job'])}."))
    lines += ["", f"| {f.t('第几次', 'Attempt')} | {f.t('修正后的成功率', 'Revised success rate')} | "
                  f"{f.t('做成比例', 'Works in')} | {f.t('继续 vs 接工作（期望差）', 'Try vs job (expected gap)')} | "
                  f"{f.t('要值得，一次成功平均需带来', 'Break-even value of a success')} |", "|---|---|---|---|---|"]
    for r in led:
        lines.append(f"| {r['attempt']} | {f.pct(r['posterior_theta_mean'])} | {f.pct(r['p_success'])} | "
                     f"{f.money(r['ev_gap'])} | {f.money(r['breakeven_mean_success_value'])} |")
    lines += ["", conclusion_sentence(res, f), "",
              f.t(f"当前假设下，一次成功平均值 {f.money(head['mean_success_value'])}。"
                  f"上表最后一列就是条件：只要你相信一次成功平均能带来超过那个数，对应那一次就值得做。",
                  f"The assumptions put the average success at {f.money(head['mean_success_value'])}. The last "
                  f"column is the condition: if you believe a success is worth more than that on average, that "
                  f"attempt is worth making.")]
    def _bin(v: float) -> str:
        # "1049.6~1100.8" ran into its neighbours; whole numbers past 100 are enough
        x = f.money_axis(v)
        return f"{x:.0f}" if abs(x) >= 100 else f"{x:g}"

    cats = []
    for i in range(len(hist["shares"])):
        a, b = hist["edges"][i], hist["edges"][i + 1]
        cats.append(f"{_bin(a)}~{_bin(b)}")
    lines += ["", _exhibit({
        "type": "grouped_bars",
        "title": f.t(f"继续做：{p['horizon_years']} 年后净资产分布", f"Trying: net worth after {p['horizon_years']} years"),
        "subtitle": f.t(f"单位：{f.money_axis_unit}；接工作的结果 {f.money(hist['job_value'])} 落在“{cats[hist['job_bin']]}”这一档",
                        f"Unit: {f.money_axis_unit}; the job path ({f.money(hist['job_value'])}) falls in the "
                        f"\"{cats[hist['job_bin']]}\" bucket"),
        "unit": "%", "categories": cats,
        "series": [{"name": f.t("占全部人生", "Share of lives"),
                    "data": [round(s * 100, 1) for s in hist["shares"]]}]})]
    return "\n".join(lines)


_KIND_TITLE = {"success": ("做成的那一遍", "A life where it works"),
               "ran_out": ("钱先烧完的那一遍", "A life where the money runs out"),
               "failed": ("做满 18 个月仍没成的那一遍", "A life that runs full term and fails")}


def _sec_lives(res, f, stories: Dict[str, str]) -> str:
    reps = res["representatives"]
    lines = [f"## 5. {f.t('三条有代表性的人生', 'Representative lives')}", ""]
    lines.append(f.t("从模拟里每种结局各挑一条“中间的”人生（按最终净资产排在该组正中间），不是最好也不是最坏。",
                     "One life per outcome, each the median of its group by final net worth — typical, not "
                     "the best or the worst."))
    for r in reps:
        zh_t, en_t = _KIND_TITLE.get(r["outcome"], (r["outcome"], r["outcome"]))
        if r["outcome"] == "failed":
            zh_t = f"做满 {res['profile']['attempt_months']} 个月仍没成的那一遍"
            en_t = f"A life that runs the full {res['profile']['attempt_months']} months and fails"
        lines += ["", f"### {f.t(zh_t, en_t)}", "", _life_facts(r, res, f)]
        if stories.get(r["outcome"]):
            lines += ["", stories[r["outcome"]]]
    if reps:
        n = len(res["job_path_quarterly"])
        cats = [f.t(f"第{q // 4 + 1}年", f"Y{q // 4 + 1}") if q % 4 == 0 else "" for q in range(n)]
        series = [{"name": f.t("接工作", "Job"), "lead": True,
                   "data": [f.money_axis(v) for v in res["job_path_quarterly"]]}]
        for r in reps:
            zh_t, en_t = {"success": ("做成", "Worked"), "ran_out": ("钱烧完", "Ran out"),
                          "failed": ("没成", "Failed")}.get(r["outcome"], (r["outcome"], r["outcome"]))
            series.append({"name": f.t(zh_t, en_t), "data": [f.money_axis(v) for v in r["path_quarterly"]]})
        lines += ["", _exhibit({"type": "timeseries",
                                "title": f.t("现金余额随时间变化", "Cash balance over time"),
                                "unit": f.money_axis_unit, "categories": cats, "series": series})]
    return "\n".join(lines)


def _life_facts(r: Dict[str, Any], res: Dict[str, Any], f: Fmt) -> str:
    regime = r.get("regime")
    job = res["headline"]["ev_job"]
    if r["outcome"] == "success":
        core = f.t(f"市场“{regime}”，第 {r['success_month']} 个月做成，这次成功带来 {f.money(r['value'])}。",
                   f"Market: {regime}. It works in month {r['success_month']}; the success pays {f.money(r['value'])}.")
    elif r["outcome"] == "ran_out":
        core = f.t(f"市场“{regime}”，第 {r['months_in_attempt']} 个月存款见底被迫停下，第 {r['rehire_month']} 个月重新上班。",
                   f"Market: {regime}. Savings run out in month {r['months_in_attempt']}; back at work in month "
                   f"{r['rehire_month']}.")
    else:
        core = f.t(f"市场“{regime}”，做满 {r['months_in_attempt']} 个月没成，第 {r['rehire_month']} 个月重新上班。",
                   f"Market: {regime}. Runs {r['months_in_attempt']} months without success; back at work in "
                   f"month {r['rehire_month']}.")
    end = f.t(f"{res['profile']['horizon_years']} 年后净资产 {f.money(r['wealth'])}，接工作是 {f.money(job)}。",
              f"Net worth after {res['profile']['horizon_years']} years: {f.money(r['wealth'])} vs "
              f"{f.money(job)} on the job path.")
    return f"*{core}{end}*" if f.zh else f"*{core} {end}*"


def _sec_variants(res, f) -> str:
    vs = res.get("variants") or []
    head = res["headline"]
    lines = [f"## 6. {f.t('改一个输入，结果怎么变', 'Change one input')}", ""]
    if not vs:
        return "\n".join(lines + [f.t("（本次没有设置对比项。）", "(No what-ifs requested.)")])
    lines.append(f.t("同一个人、同一组随机数，只改一个条件，所以差别完全来自这个条件。",
                     "Same person, same random draws, one input changed — so every difference comes from that input."))

    def _stop(v):
        s = v.get("stop_after")
        if s is None:
            return f.t("一次都不值得", "none")
        if v.get("ledger_max_attempt") and s >= v["ledger_max_attempt"]:
            return f.t(f"至少到第 {s} 次", f"through {s}+")
        return f.t(f"到第 {s} 次", f"up to {s}")

    base = {"label": f.t("原始情形", "As given"), "runway_months": res["runway_months"],
            "p_success": head["p_success_mc"], "ev_gap": head["ev_gap"],
            "p_try_beats_job": head["p_try_beats_job"], "stop_after": res["stop_after"],
            "ledger_max_attempt": res.get("ledger_max_attempt"),
            "breakeven_mean_success_value": head["breakeven_mean_success_value"]}
    rows = [base] + vs
    lines += ["", f"| {f.t('情形', 'Case')} | {f.t('存款能撑', 'Runway')} | {f.t('做成比例', 'Works in')} | "
                  f"{f.t('继续 vs 接工作（期望差）', 'Try vs job (expected gap)')} | "
                  f"{f.t('要值得，一次成功平均需带来', 'Break-even value of a success')} | "
                  f"{f.t('值得继续的次数', 'Worth trying')} |", "|---|---|---|---|---|---|"]
    for v in rows:
        lines.append(f"| {v['label']} | {f.months(v['runway_months'])} | {f.pct(v['p_success'])} | "
                     f"{f.money(v['ev_gap'])} | {f.money(v['breakeven_mean_success_value'])} | {_stop(v)} |")
    for v in vs:
        dp = v["p_success"] - head["p_success_mc"]
        dg = v["ev_gap"] - head["ev_gap"]
        lines += ["", f.t(
            f"**{v['label']}**：做成比例从 {f.pct(head['p_success_mc'])} 变为 {f.pct(v['p_success'])}"
            f"（{'+' if dp >= 0 else '−'}{f.pct(abs(dp))}），与接工作的期望差{'缩小' if dg > 0 else '扩大'} {f.money(abs(dg))}。",
            f"**{v['label']}**: success share moves from {f.pct(head['p_success_mc'])} to {f.pct(v['p_success'])} "
            f"({'+' if dp >= 0 else '−'}{f.pct(abs(dp))}); the expected gap to the job "
            f"{'narrows' if dg > 0 else 'widens'} by {f.money(abs(dg))}.")]
        rw0, rw1 = res["runway_months"], v["runway_months"]
        L = res["profile"]["attempt_months"]
        if abs(dp) < 1e-9 and abs(dg) < 1.0:
            lines.append("")
            lines.append(f.t(
                f"这个条件没有改变结果：原来的存款已经够撑满整段 {f.months(L)}，钱不是瓶颈，多出来的存款两条路上都一样多。",
                f"This change makes no difference: the original savings already cover the full {f.months(L)}, "
                f"so money is not the constraint, and the extra savings sit equally on both paths."))
        elif dp > 0 and dg < 0 and math.isfinite(rw0) and rw1 > rw0:
            extra = min(rw1, res["profile"]["attempt_months"]) - min(rw0, res["profile"]["attempt_months"])
            lines.append("")
            lines.append(f.t(
                f"成功率升了，期望差反而扩大：钱更多，没成的那些人生也会多撑 {f.months(extra)}才回去上班，"
                f"多出来的这段时间没有工资。多出的成功机会，抵不上所有失败人生一起多付的这笔代价——"
                f"除非一次成功的价值高于上表的临界值。",
                f"The odds go up but the gap widens: with more money, the lives that fail also hold out "
                f"{f.months(extra)} longer before going back to work, unpaid. The extra chances of success do "
                f"not cover that cost across all the failing lives — unless a success is worth more than the "
                f"break-even value in the table."))
    lines += ["", _exhibit({"type": "comparison", "title": f.t("做成比例：原始 vs 改一个输入", "Success share: as given vs one change"),
                            "unit": "%", "series": [{"label": v["label"], "value": round(v["p_success"] * 100, 1),
                                                     "primary": i == 0} for i, v in enumerate(rows)]})]
    return "\n".join(lines)


_ID_IN_PARENS = re.compile(r"\s*[（(]\s*[a-z][a-z0-9]*(?:_[a-z0-9]+)+\s*[）)]")


def _no_ids(text: Any) -> str:
    """The world builder sometimes echoes input ids: "MBA后薪资（post_mba_salary）"."""
    return _ID_IN_PARENS.sub("", str(text or ""))


def _sec_world(world: Dict[str, Any], f: Fmt, note: str) -> str:
    world = {**world,
             "summary": _no_ids(world.get("summary")),
             "nodes": [{**n, "role": _no_ids(n.get("role", ""))} for n in world.get("nodes", [])],
             "key_variables": [_no_ids(v) for v in world.get("key_variables") or []],
             "risks": [_no_ids(r) for r in world.get("risks") or []]}
    lines = [f"## 7. {f.t('这个人的世界', 'The world around this person')}", ""]
    if world.get("summary"):
        lines += [world["summary"], ""]
    kind_zh = {"self": "本人", "person": "身边的人", "organization": "机构", "market": "市场", "channel": "外部变量"}
    lines += [f"| {f.t('谁/什么', 'Who / what')} | {f.t('类型', 'Kind')} | {f.t('和这个决定的关系', 'Bearing on the decision')} |",
              "|---|---|---|"]
    for n in world.get("nodes", []):
        lines.append(f"| {n['name']} | {f.t(kind_zh.get(n['kind'], n['kind']), n['kind'])} | {n.get('role', '')} |")
    if world.get("key_variables"):
        sep = "；" if f.zh else "; "
        lines += ["", f.t("**决定结果的变量：**", "**Variables that move the outcome:** ")
                  + sep.join(world["key_variables"])]
    if world.get("risks"):
        lines += ["", f.t("**模型之外的风险：**", "**Risks outside the model:**")]
        lines += [f"- {r}" for r in world["risks"]]
    if note:
        lines += ["", note]
    return "\n".join(lines)


_PARAM_LABEL = {
    "base_success_rate": ("同类创业者单次成功率（基准）", "Base success rate per attempt"),
    "prior_strength": ("一次尝试能说明多少（先验强度 κ）", "Evidence per attempt (prior strength κ)"),
    "success_weight": ("一次小成功折算成几次成功", "Weight of a small success"),
    "success_value_median": ("一次成功带来的总收入（中位数）", "Value of a success (median)"),
    "success_value_p90": ("一次成功带来的总收入（前 10%）", "Value of a success (90th pct)"),
    "salary_growth": ("年薪年涨幅", "Yearly raise"),
    "reemploy_salary_factor": ("失败后重新就业的薪资折扣", "Re-hire salary factor"),
    "job_search_months_low": ("失败后找工作月数（短）", "Job search months (low)"),
    "job_search_months_high": ("失败后找工作月数（长）", "Job search months (high)"),
    "monthly_burn": ("每月生活开支（题目未给，估计值）", "Monthly living cost (not given; estimated)"),
}
_PROFILE_LABEL = {
    "age": ("年龄", "Age"), "prior_failures": ("之前失败次数", "Past failed attempts"),
    "prior_successes": ("之前的小成功", "Past small successes"), "savings": ("存款", "Savings"),
    "monthly_burn": ("每月生活开支", "Monthly living cost"), "offer_salary": ("录用年薪", "Offer salary"),
    "attempt_months": ("这一次计划做多久", "Planned attempt length"), "horizon_years": ("比较的年限", "Horizon"),
}


def _link_text(title: str) -> str:
    """A web page's title as link text: markdown characters out, one line."""
    t = re.sub(r"[*_`\[\]<>|#]+", " ", str(title or ""))
    return re.sub(r"\s+", " ", t).strip()[:140]


def _fmt_param(name: str, v: Optional[float], f: Fmt) -> str:
    if v is None:
        return "—"
    if name in ("base_success_rate", "salary_growth"):
        return f.pct(v)
    if name in ("success_value_median", "success_value_p90", "monthly_burn"):
        return f.money(v)
    if name == "reemploy_salary_factor":
        return f.pct(v)
    if name.startswith("job_search"):
        return f.months(v)
    return f"{v:g}"


def _fmt_profile(name: str, v: Any, f: Fmt) -> str:
    if v is None:
        return "—"
    if name in ("savings", "monthly_burn", "offer_salary"):
        return f.money(v)
    if name == "attempt_months":
        return f.months(v)
    if name == "horizon_years":
        return f.t(f"{v} 年", f"{v} years")
    return f"{v:g}" if isinstance(v, float) else str(v)


def _sec_assumptions(res, profile_info, assm_info, f) -> str:
    lines = [f"## 8. {f.t('假设与来源', 'Assumptions and sources')}", "",
             f"### {f.t('这个人（来自题目）', 'The person (from the question)')}", "",
             f"| {f.t('项目', 'Item')} | {f.t('取值', 'Value')} | {f.t('来源', 'Source')} |", "|---|---|---|"]
    provided = set(profile_info.get("provided") or [])
    filled = set((assm_info.get("filled_profile") or {}).keys())
    for k, (zl, el) in _PROFILE_LABEL.items():
        v = res["profile"].get(k)
        src = (f.t("题目给出", "stated") if k in provided else
               f.t("估计（题目未给）", "estimated (not stated)") if k in filled else f.t("默认", "default"))
        lines.append(f"| {f.t(zl, el)} | {_fmt_profile(k, v, f)} | {src} |")

    lines += ["", f"### {f.t('模型假设', 'Model assumptions')}", "",
              f"| {f.t('假设', 'Assumption')} | {f.t('取值', 'Value')} | {f.t('合理区间', 'Range')} | "
              f"{f.t('来源', 'Source')} | {f.t('理由', 'Why')} |", "|---|---|---|---|---|"]
    sources = assm_info.get("sources") or []
    for name, meta in (assm_info.get("params") or {}).items():
        zl, el = _PARAM_LABEL.get(name, (name, name))
        if meta.get("source_kind") == "web":
            src = ", ".join(f"[{n}]" for n in meta.get("citations") or [])
        elif meta.get("source_kind") == "default":
            src = f.t("默认值", "default")
        else:
            src = f.t("模型估计", "model estimate")
        rng = f"{_fmt_param(name, meta.get('low'), f)} – {_fmt_param(name, meta.get('high'), f)}"
        lines.append(f"| {f.t(zl, el)} | {_fmt_param(name, meta.get('value'), f)} | {rng} | {src} | "
                     f"{(meta.get('rationale') or '').replace('|', '/')} |")
    regimes = res["assumptions"].get("market_regimes") or []
    if regimes:
        lines += ["", f.t("市场冷热：", "Market regimes: ") + f.t("；", "; ").join(
            f.t(f"{r[0]} 概率 {f.pct(r[1])}、成功率 ×{r[2]:g}", f"{r[0]} {f.pct(r[1])} (success ×{r[2]:g})")
            for r in regimes)]
    if sources:
        lines += ["", f"**{f.t('检索来源', 'Sources')}**", ""]
        lines += [f"{s['n']}. [{_link_text(s['title']) or s['url']}]({s['url']})" for s in sources]
    else:
        lines += ["", f.t("本次没有拿到联网检索结果，所有假设均为模型估计，请按自己的判断核对。",
                          "No web search results were available for this run; every assumption is a model "
                          "estimate.")]
    lines += ["", f"### {f.t('方法', 'Method')}", "", f.t(
        f"蒙特卡洛 {res['method']['sims']:,} 遍（随机种子 {res['method']['seed']}）。真实成功率用 Beta 分布描述，"
        f"每失败一次按贝叶斯规则往下修正；成功出现的月份在整段时间里均匀分布，存款见底即停止；成功回报按对数正态分布抽取。"
        f"生活开支两条路都扣，所以差别只来自收入。没有计入：税、融资稀释、做的过程中的兼职收入、学到的经验让下一次更容易。",
        f"Monte Carlo, {res['method']['sims']:,} lives (seed {res['method']['seed']}). The true success rate is a Beta "
        f"distribution revised down by Bayes' rule after each failure; the success month is uniform over the "
        f"attempt and the attempt stops when savings hit zero; the value of a success is log-normal. Living costs "
        f"are charged on both paths, so the gap comes from income alone. Not modelled: taxes, dilution, side "
        f"income while building, and learning that makes the next attempt easier.")]
    return "\n".join(lines)


# ──────────────────────────────────────────────────────────────── LLM ──

def _narrative_sys(lang: str) -> str:
    language = "Simplified Chinese" if lang == "zh" else "English"
    return (
        "You write short connective prose for a personal decision report. All numbers "
        "are already computed and given to you as formatted strings. HARD RULE: you "
        "may only use numbers that appear verbatim in the FACTS; never compute, round "
        "differently, or invent a figure. Do not give advice or tell the person what to "
        "do — describe what the simulation shows.\n"
        "Return ONLY this JSON object:\n"
        "{\n"
        '  "framing": "2-3 sentences: what drives the conclusion (runway, odds after the '
        'failures, the value a success must reach)",\n'
        '  "stories": {"success": "...", "ran_out": "...", "failed": "..."}  // 3-4 sentences '
        "each, second person, concrete and human; only for kinds present in FACTS.representatives,\n"
        '  "world_note": "1-2 sentences on which people/organisations in the world matter most"\n'
        "}\n"
        f"Write in {language}. No prose outside the JSON."
    )


_NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _numbers(text: str) -> List[str]:
    return [n.replace(",", "").rstrip(".") for n in _NUM_RE.findall(text or "")]


def _bad_numbers(text: str, allowed: set) -> List[str]:
    out = []
    for n in _numbers(text):
        if n in allowed:
            continue
        # tolerate small counting words like "3 sentences", ordinals ≤ 12
        try:
            if float(n) <= 12 and float(n) == int(float(n)):
                continue
        except ValueError:
            pass
        out.append(n)
    return out


def _strip_bad_sentences(text: str, allowed: set) -> str:
    parts = re.split(r"(?<=[。！？.!?])\s*", text or "")
    return "".join(p if not _bad_numbers(p, allowed) else "" for p in parts).strip() \
        if _CJK_RE.search(text or "") else " ".join(
            p for p in parts if p and not _bad_numbers(p, allowed)).strip()


_CJK_RE = re.compile(r"[一-鿿]")


def _facts_for_llm(res, profile_info, world, f) -> Tuple[Dict[str, Any], set]:
    head = res["headline"]
    led = res["ledger"]
    facts = {
        "decision": profile_info.get("summary"),
        "conclusion": conclusion_sentence(res, f),
        "horizon": f.t(f"{res['profile']['horizon_years']} 年", f"{res['profile']['horizon_years']} years"),
        "prior_failures": res["profile"]["prior_failures"],
        "next_attempt": led[0]["attempt"] if led else None,
        "success_share": f.pct(head["p_success_mc"]),
        "runway": f.months(res["runway_months"]),
        "attempt_length": f.months(res["profile"]["attempt_months"]),
        "ran_out_share": f.pct(res["outcome_mix"]["ran_out"]),
        "try_beats_job_share": f.pct(head["p_try_beats_job"]),
        "expected_gap_try_minus_job": f.money(head["ev_gap"]),
        "job_path_net_worth": f.money(head["ev_job"]),
        "breakeven_success_value_next_attempt": f.money(led[0]["breakeven_mean_success_value"]) if led else None,
        "assumed_mean_success_value": f.money(head["mean_success_value"]),
        "savings": f.money(res["profile"]["savings"]),
        "monthly_burn": f.money(res["profile"]["monthly_burn"]),
        "offer_salary": f.money(res["profile"]["offer_salary"]),
        "representatives": [
            {"kind": r["outcome"], "facts": _life_facts(r, res, f).strip("*")}
            for r in res["representatives"]],
        "world": {"summary": world.get("summary"),
                  "nodes": [f"{n['name']}: {n.get('role', '')}" for n in world.get("nodes", [])]},
    }
    blob = json.dumps(facts, ensure_ascii=False)
    allowed = set(_numbers(blob))
    return facts, allowed


def write_narrative(res, profile_info, world, f: Fmt,
                    complete_fn: Optional[CompleteFn]) -> Dict[str, Any]:
    out = {"framing": "", "stories": {}, "world_note": "", "audit": {"retried": False, "stripped": []}}
    if complete_fn is None:
        return out
    facts, allowed = _facts_for_llm(res, profile_info, world, f)
    lang = "zh" if f.zh else "en"
    user = "FACTS:\n" + json.dumps(facts, ensure_ascii=False, indent=1) + "\n\nOutput the JSON object."
    obj = None
    for attempt in range(2):
        try:
            m = _JSON_RE.search(complete_fn(_narrative_sys(lang), user) or "")
            obj = json.loads(m.group(0)) if m else None
        except Exception:  # noqa: BLE001
            obj = None
        if not isinstance(obj, dict):
            continue
        texts = [str(obj.get("framing") or ""), str(obj.get("world_note") or "")] + \
            [str(v or "") for v in (obj.get("stories") or {}).values()]
        bad = sorted({b for t in texts for b in _bad_numbers(t, allowed)})
        if not bad or attempt == 1:
            break
        out["audit"]["retried"] = True
        user += (f"\n\nYour previous answer used numbers that are not in FACTS: {', '.join(bad)}. "
                 "Rewrite using only numbers that appear in FACTS (or none).")
    if not isinstance(obj, dict):
        return out

    def _clean(t: str) -> str:
        t = str(t or "").strip()
        bad = _bad_numbers(t, allowed)
        if bad:
            out["audit"]["stripped"].extend(bad)
            t = _strip_bad_sentences(t, allowed)
        return t

    out["framing"] = _clean(obj.get("framing"))
    out["world_note"] = _clean(obj.get("world_note"))
    st = obj.get("stories") if isinstance(obj.get("stories"), dict) else {}
    out["stories"] = {k: _clean(v) for k, v in st.items() if k in ("success", "ran_out", "failed")}
    return out


# ───────────────────────────────────────────────────────────── assemble ──

_EXHIBIT_SPLIT = re.compile(r"(\[\[exhibit\]\].*?\[\[/exhibit\]\])", re.DOTALL)
_ASCII_CJK_QUOTE = re.compile(r'"([^"\n]*[一-鿿][^"\n]*)"')


def protect_cjk_quotes(md: str) -> str:
    """Turn “…” / "…中文…" in prose into 「…」.

    The shared report renderer (data_adapter._strip_bilingual_quotes) was built
    for English reports and deletes any double-quoted string that contains
    Chinese — in a Chinese report that silently eats words mid-sentence.
    Corner brackets are untouched by it. Exhibit JSON is left alone."""
    out = []
    for i, seg in enumerate(_EXHIBIT_SPLIT.split(md or "")):
        if i % 2 == 1:          # an exhibit block
            out.append(seg)
            continue
        seg = seg.replace("“", "「").replace("”", "」")
        seg = _ASCII_CJK_QUOTE.sub(lambda m: "「" + m.group(1) + "」", seg)
        out.append(seg)
    return "".join(out)

def build_report(question: str, profile_info: Dict[str, Any], world: Dict[str, Any],
                 assm_info: Dict[str, Any], res: Dict[str, Any],
                 complete_fn: Optional[CompleteFn] = None,
                 use_llm: bool = True) -> Dict[str, Any]:
    """→ {"title", "summary", "markdown", "narrative_audit"}"""
    lang = profile_info.get("lang") or "en"
    f = Fmt(lang, res["profile"].get("currency") or "USD")
    if use_llm and complete_fn is None:
        try:
            from ..llm_adapter import complete as _c  # type: ignore
            complete_fn = lambda s, u: _c(s, u, temperature=0.5, max_tokens=2500)  # noqa: E731
        except ImportError:
            complete_fn = None
    nar = write_narrative(res, profile_info, world, f, complete_fn if use_llm else None)

    title = f.t("个人决策推演：", "Personal decision: ") + (
        " vs ".join(o.get("label", "") for o in profile_info.get("options") or []) or question[:60])
    parts = [
        _sec_conclusion(res, f, nar["framing"]),
        _sec_odds(res, f),
        _sec_cost(res, f),
        _sec_threshold(res, f),
        _sec_lives(res, f, nar["stories"]),
        _sec_variants(res, f),
        _sec_world(world, f, nar["world_note"]),
        _sec_assumptions(res, profile_info, assm_info, f),
    ]
    md = protect_cjk_quotes(f"# {title}\n\n" + "\n\n".join(parts) + "\n")
    return {"title": title, "summary": conclusion_sentence(res, f), "markdown": md,
            "narrative_audit": nar["audit"]}
