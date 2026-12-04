"""
code_builder.py — the LLM writes the decision model as code; the code tests it.

    model = build_code_model(question, intake, world, complete_fn)

Loop (after Squiggle AI's generate → run → fix-until-it-runs → adjust):
  1. draft: parameters + events (JSON) and path(life, option) (Python, toolkit only)
  2. validate: whitelist, compile, run every option in a few hundred lives and
     with every parameter at its low and high end — any error goes back to the
     model verbatim and it fixes the code (≤ 4 rounds)
  3. test: behaviour checks that do not depend on the kind of question —
     a parameter that changes nothing, an income that lowers net worth, a
     cost that raises it, a monthly amount counted twice, results that never
     vary, options that never differ, raw scores outside 0-10
  4. review: the model sees its own code, a quick simulation and what the
     tests found, and returns a corrected version (≤ 2 rounds); the candidate
     with the fewest test findings wins

Raises CodeBuildError when no version runs — decision_model falls back to the
JSON schema builder.
"""

from __future__ import annotations

import ast
import json
import math
import math
import random
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from . import decision_model as dm
    from . import generic_engine as ge
    from . import model_code as mc
except ImportError:  # standalone
    import decision_model as dm  # type: ignore
    import generic_engine as ge  # type: ignore
    import model_code as mc  # type: ignore

CompleteFn = Callable[[str, str], str]

ROLES = ("income", "cost", "asset", "debt", "rate", "probability", "score", "time", "other")
TRIAL_LIVES = 200
PROBE_LIVES = 300


class CodeBuildError(RuntimeError):
    pass


# ───────────────────────────────────────────────────────────────── prompts ──

def _sys(lang: str) -> str:
    language = "Simplified Chinese" if lang == "zh" else "English"
    return (
        "You write a QUANTITATIVE DECISION MODEL as code, for a Monte-Carlo simulation of one "
        "person's choice. You do not give advice; you write down how each option could unfold, "
        "with honest uncertainty. Thousands of lives are simulated: each life draws every "
        "parameter within its range and its own luck, and calls your function once per option.\n\n"
        "Reply with exactly two fenced blocks and nothing else:\n"
        "```json\n"
        "{\n"
        '  "horizon_months": int,     // 12-120: long enough to see the CONSEQUENCES, not just the transition\n'
        '  "params": [ {"id": "snake_case", "label": "...", "kind": "money|prob|days|weeks|months|years|score|ratio|count|number|fx",\n'
        '               "role": "income|cost|asset|debt|rate|probability|score|time|other",\n'
        '               "per": "month|once|year|none",   // for money: is it an amount per month or a one-off?\n'
        '               "currency": "HKD",              // money only, and only when NOT the main currency\n'
        '               "condition_subject": "<exact subject from SHARED CONDITIONS, when relevant>",\n'
        '               "value": number, "low": number, "high": number,\n'
        '               "source": "[n] or \\"model estimate\\"", "rationale": "one short sentence"} ],\n'
        '  "events": [ {"id": "<life.event key or exact life.pick key:outcome>", "label": "reader-facing event name"} ],\n'
        "                              // for life.pick declare each outcome as \"key:name\"\n"
        '  "answers": [               // EVERY question the person asks, in their words, and how the model answers it\n'
        '                              // include "request": "<id>" on answers to the typed requests below\n'
        '    {"q": "...", "how": "compare"},                          // which option is better overall\n'
        '    {"q": "...", "how": "event", "event": "<exact event id or pick key:outcome>"},\n'
        '    {"q": "...", "how": "risks", "events": ["<exact id>", "..."]},  // relevant adverse outcomes\n'
        '    {"q": "...", "how": "money_difference", "option": "o1", "against": "o2"},\n'
        '                              // compare the options at the agreed horizon; the engine uses the money ledgers\n'
        '    {"q": "...", "how": "metric", "metric": "<id>", "label": "...", "unit": "money|months|count|number",\n'
        '     "funding": "spending|savings_used|new_borrowing" },       // funding only for led.funding metrics\n'
        '                              // a number path() computes and returns next to the dimensions\n'
        '    {"q": "...", "how": "threshold", "param": "<param id>", "low": number, "high": number,\n'
        '     "count_basis": "previous|ordinal" },                     // only for ordinal_threshold requests\n'
        '                              // "from which X on is the other option better": X is swept over [low, high]\n'
        '    {"q": "...", "how": "what_if", "label": "...", "change": {"<param id>": number}},\n'
        '                              // "what if ...": the same lives with those numbers changed\n'
        '    {"q": "...", "how": "cannot", "why": "..."}              // only when the model truly cannot answer\n'
        "  ]\n"
        "}\n"
        "```\n"
        "```python\n"
        "def path(life, option):\n"
        "    ...\n"
        "```\n\n"
        "THE TOOLKIT (the only things the code may call):\n"
        f"{mc.TOOLKIT_DOC}\n"
        "RULES:\n"
        "- Every number comes from life.p(\"<declared param id>\") (or is a plain constant that needs no "
        "uncertainty). Every uncertain number is a param with a range a careful analyst would defend. "
        "Probabilities are 0-1, rates are yearly ratios (0.035), money is per month where it recurs.\n"
        "- The person's stated numbers (INPUTS with stated=true) are facts: declare them with their id, "
        "value=low=high=the stated value, and use them. INPUTS with value null must be estimated.\n"
        "- A stated fixed amount or duration keeps its value in every life. Do not multiply it by a random "
        "factor or cut off a scheduled payment, expense or salary unless the question says it changes or stops. "
        "Keep scheduled obligations on the ledger if there is a shortfall. A timing what-if must change a date "
        "used by the flow, not merely set its amount to the same value.\n"
        "- Money = net worth at the horizon. Start with the savings (led.cash), add every income and "
        "subtract every cost on EVERY path with led.monthly — the same income on every path where it "
        "continues, each path's own costs (rent vs mortgage, tuition, childcare). Money kept is invested: "
        "give the ledger a cash_return param. Something bought keeps value: led.buy / led.asset. Money "
        "borrowed: led.loan or led.buy (never also subtract the same payment by hand). Return the ledger.\n"
        "- \"per\" is how the number is written, and the person's INPUTS keep the unit on their card "
        "(money_per_month / money_per_year / money = one-off): in led.monthly a yearly amount is divided by 12, "
        "a one-off amount goes in once (led.cash / led.invest / led.buy) — never charge it every month as it is.\n"
        "- Keep it fast: thousands of lives run this code. Use led.monthly with start/end/growth for "
        "anything that recurs (an income lost for some months = a negative led.monthly over those months) "
        "— never loop month by month.\n"
        "- Uncertain things that may or may not happen are life.event(...) with a probability param and a "
        "window. Include at least 1-2 timed downside/risk events for risky options (e.g. early churn, "
        "acquisition stall, cash crunch, or layoff/delay) with explicit month windows so failure timing "
        "is observable. A follow-up (re-employment after a job loss, recovery after an illness) is an event called "
        "only when its trigger happened, with a window after the trigger's month. Alternative outcomes of the "
        "same thing (finds a job / does not) are ONE life.pick. Something that surely happens is not an event.\n"
        "- Declare a reader-facing label in events for each life.event key and each individual life.pick "
        "outcome. The group alone is insufficient. For life.pick(\"job\", {\"found\": ..., \"none\": ...}), "
        "declare both job:found and job:none, with distinct complete phrases in the report language. "
        "Keep internal keys and abbreviations out of labels, including when the outcome dictionary is a variable.\n"
        "- An option that DELAYS something (a child in 2-3 years, buying later) still gets it later: model "
        "it in that month — waiting is not the same as never.\n"
        "- Score dimensions: return a 0-10 level for this path in this life, from score params (ranges of at "
        "least ±1.5) shifted by what happened (events). Respect each dimension's better direction: for "
        "better=\"lower\" a higher level is worse.\n"
        "- Measure dimensions: use the raw numeric quantity in its stated unit over the stated period. "
        "Use the same value for a metric answer measuring this quantity by referencing the dimension ID. "
        "A fixed measure is a calculation from the stated facts. Never normalize, invert, clip or randomize it. "
        "For example, weekly minutes are round-trip minutes times office days and a cost comparison returns "
        "the actual cost as a positive amount with direction lower. Do not substitute net wealth for cost.\n"
        "- Horizon: the payoff of most life choices comes AFTER the transition; career, education, housing "
        "and family decisions usually need 60-120 months.\n"
        "- Ground every number in the question, the search results and common knowledge; do not make one "
        "option look good to be encouraging. REALISM & MARKET FRICTION: model realistic transition lags, "
        "switching costs, acquisition ramp-up, retention decay, and fixed burn floors rather than "
        "idealized instant jumps (e.g. new products ramp over months with early churn; cold labor "
        "markets lengthen search and trigger gradual disengagement rather than instant mass exits). "
        "When comparing 3-4 strategies from the same starting point, give each strategy its own distinct "
        "pricing/conversion/cost/risk mechanics so they genuinely diverge across scenarios. When a "
        "search result states a number you use (a price, a rate, a "
        "salary, a probability), set the param's value/range from it and its source to \"[n]\"; a source is "
        "cited only for a number that result actually contains.\n"
        "- Answer what is asked: list in \"answers\" ONLY the main decision (\"compare\") and the subquestions "
        "or what-ifs EXPLICITLY asked in the Question (matching TYPED REQUESTS). NEVER invent extra spending, "
        "savings, or probability questions that the person did not ask. Build the model so each asked question "
        "can be answered — a what-if changes params that really drive the result (\"had one small success before\" "
        "needs a param the success odds depend on; \"twice the savings\" needs savings to matter, e.g. a longer "
        "runway); \"from which attempt / price / days / salary on\" is a threshold over a param the result depends "
        "on; amounts asked for are separate metrics returned by path(). Name what each metric actually measures, "
        "in the main currency for money. Spending, savings withdrawn, new borrowing, extra savings and pay forgone "
        "are different amounts. Only use led.funding(\"spending\", ...) when the person asks for total cash "
        "outflows of an activity (it sums ALL ledger cash outflows in [start, end]); NEVER use led.funding for "
        "forgone salary, extra savings, or an incremental item cost — compute those as plain numeric metrics "
        "without \"funding\". Past experience, base rates and history the person states should shape the probabilities.\n"
        "- The engine answers typed cash_zero_month, cash_first_missed, cash_unpaid, cash_can_pay, cash_min and cash_end directly "
        "from the money ledger. Keep confirmed scheduled payments on the ledger through the requested date so the "
        "engine can distinguish a shortfall from having completed all payments. Do not add a threshold or duplicate "
        "what_if answer for any of these. In ZERO CASH RETURN cases do not propose an estimated return.\n"
        "- Respect each typed request id. Ordinal/count thresholds sweep a used kind=count parameter with whole "
        "bounds spanning at most 30 steps. For ordinal_threshold, use count_basis=previous for how many attempts "
        "already happened, or ordinal for the number of the attempt being simulated. Do not substitute a success "
        "probability. General threshold requests (rent, travel days, salary, etc.) sweep whichever used numeric "
        "parameter the question asks about, with explicit low < high. Bind typed cash questions (spending, "
        "savings_used, new_borrowing) to the named led.funding kind and use the actual activity's dates. "
        "A duration_input bounds the window to that activity, and a path that does not take part must omit that metric. "
        "Use the SAME end value for activity spending and led.funding: if you have a branch that ends the activity "
        "at stop and starts a different path then, pass stop, even if the planned duration is longer.\n"
        "- Currencies: every amount keeps the currency it is stated in (by the person or by a search "
        "result) — never convert by hand. A money param in another currency than the main one sets its "
        "\"currency\", and each such currency needs ONE exchange-rate param {\"id\": \"fx_hkd\", \"kind\": "
        "\"fx\", \"currency\": \"HKD\", \"value\": <main-currency units per 1 HKD>, \"low\", \"high\"} with "
        "an honest range. life.p() returns such amounts already converted; the code never uses fx params.\n"
        f"- Labels and rationale in {language}. Ids and code in English.\n"
    )


def _review_sys(lang: str) -> str:
    language = "Simplified Chinese" if lang == "zh" else "English"
    return (
        "You REVIEW a decision model written as code before it is simulated. You get the question, the "
        "declarations, the code, a quick simulation of it and what automatic tests found. Fix modelling "
        "mistakes and return the corrected model in the same two-block format (```json then ```python).\n"
        "CHECKLIST:\n"
        "1. Money: every path has the person's savings, every income that continues on it and its own costs; "
        "returns on money kept via cash_return; assets bought and loans owed via the ledger.\n"
        "2. A test finding means the code does not do what the declarations say — fix the code (or the "
        "declaration if the role was wrong). A param that changes nothing is either missing from the code "
        "or not needed.\n"
        "3. Events: realistic probabilities and timing; follow-ups only after their trigger; exclusive "
        "outcomes as one life.pick. Declare each exact key:outcome with a reader-facing label describing "
        "what actually happens, without changing the model's logic just to repair its labels. "
        "For a probability about a specific outcome, answer with key:outcome.\n"
        "4. Scores plausible for THIS person, ranges admit doubt, direction respected.\n"
        "5. A result identical in the 10th and 90th percentile means an uncertainty is missing.\n"
        "6. Keep the person's stated numbers exactly; keep option and dimension ids.\n"
        "7. Keep an answer for every explicit subquestion and requested what-if. Do NOT add questions or metrics "
        "the person did not ask. A threshold must vary the quantity they asked about; if the model cannot "
        "identify that threshold, keep the question with how=cannot and explain why. Verify each metric's "
        "label against its formula, including whether it measures total spending, savings drawn down, extra savings, "
        "or income forgone (never use led.funding for forgone income or extra savings).\n"
        "8. Preserve typed request ids and their exact quantity. Ordinal sweeps need integer bounds, "
        "a kind=count parameter, and count_basis=previous or ordinal; general thresholds sweep the named numeric "
        "parameter with low < high. Typed cash metrics (spending, savings_used, new_borrowing) must use the "
        "corresponding ledger funding kind, bounded to the actual period. Check whether the code uses the actual "
        "stop time or quietly reports cash flows after switching to another path.\n"
        "9. Treat an unresolved cash shortfall as a path error. Before committing a payment the person cannot "
        "cover, model a feasible decision: reduce or defer costs, stop the activity, switch to paid work with its "
        "realistic income timing, or borrow with explicit availability and repayment. End the old expenses when "
        "they stop and use that end for funding and pay-forgone metrics. A warning, a negative balance carried "
        "forward, or a fictitious cash credit does not resolve the shortfall.\n"
        f"Before the blocks, one line per fix starting with \"- \". Labels in {language}.\n\n"
        f"THE TOOLKIT:\n{mc.TOOLKIT_DOC}"
    )


def _user(question: str, intake: Dict[str, Any], world_brief: str, ev_text: str) -> str:
    return (f"Question:\n{question}\n\n"
            f"OPTIONS (use these ids as `option`):\n{json.dumps(intake['options'], ensure_ascii=False)}\n\n"
            f"DIMENSIONS (return one value per id):\n{json.dumps(intake['dimensions'], ensure_ascii=False)}\n\n"
            f"INPUTS (the person's numbers):\n{json.dumps(intake.get('inputs') or [], ensure_ascii=False)}\n\n"
            f"SHARED CONDITIONS (quoted from the person):\n{json.dumps(intake.get('shared_conditions') or [], ensure_ascii=False)}\n\n"
            f"TYPED REQUESTS (include request=id on each answer):\n{json.dumps(intake.get('answer_requests') or [], ensure_ascii=False)}\n\n"
            "For confirmed_change, use those exact input ids in path() and those exact target values. "
            "For pending_share, change only a distinct ratio or probability for the share being covered.\n\n"
            "Apply the same amounts and timing to every option for each shared condition. A shared cost may be "
            "omitted from every path if its amount is unspecified and the question does not ask for an absolute total. "
            "Never add an option-specific amount for it based on research. Use the person's duration "
            "in its own unit; convert days to months with /30, weeks with *7/30 and years with *12 for ledger times.\n\n"
            f"Main currency (net worth is counted in it): {intake.get('currency') or 'USD'}\n"
             f"Horizon: {dm.horizon_label(intake)}\n\n"
            + ("ZERO CASH RETURN: every option uses led = life.ledger() with no cash interest.\n\n"
               if intake.get("zero_cash_return") else "")
            +
            f"Person-centred world:\n{world_brief}\n\n"
            + (f"Search results:\n{ev_text}\n\n" if ev_text else
               "No web search results — every source is \"model estimate\".\n\n")
            + "Write the two blocks.")


# ─────────────────────────────────────────────────────────── parse & build ──

_BLOCK = re.compile(r"```(json|python|py)?\s*\n(.*?)```", re.S | re.I)


def parse_reply(text: str) -> Tuple[Optional[Dict[str, Any]], Optional[str], List[str]]:
    """→ (declarations, code, change lines)."""
    obj, code = None, None
    for lang, body in _BLOCK.findall(text or ""):
        lang = (lang or "").lower()
        if lang == "json" or (not lang and body.lstrip().startswith("{")):
            obj = obj or dm._parse(body)
        elif lang in ("python", "py") or "def path" in body:
            code = code or body.strip()
    if code is None and "def path" in (text or ""):
        code = text[text.index("def path"):].strip()
    changes = [l.strip()[2:].strip() for l in (text or "").split("```")[0].splitlines()
               if l.strip().startswith("- ")][:12]
    return obj, code, changes


def assemble(obj: Dict[str, Any], code: str, intake: Dict[str, Any],
             sources: List[Dict[str, Any]]) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    """Declarations + code → a model the engine runs, or (None, errors).
    Errors are exact and meant for the model to fix."""
    errors: List[str] = []
    if not isinstance(obj, dict):
        return None, ["the ```json block is missing or not valid JSON"]
    if not code:
        return None, ["the ```python block with def path(life, option) is missing"]
    try:
        _, used = mc.compile_path(code)
    except mc.CodeModelError as e:
        return None, [f"code rejected: {e}"]
    raw_params = obj.get("params") or []
    base = intake.get("currency") or "USD"
    params = dm._clean_params(raw_params, intake.get("inputs") or [], sources, base)
    by_id = {str(p.get("id")): p for p in raw_params if isinstance(p, dict)}
    subjects = {c["subject"] for c in intake.get("shared_conditions") or []}
    for pid, p in params.items():
        rp = by_id.get(pid) or {}
        subject = rp.get("condition_subject")
        if isinstance(subject, str) and subject in subjects:
            p["condition_subject"] = subject
        role = str(rp.get("role") or "").lower()
        p["role"] = role if role in ROLES else "other"
        per = str(rp.get("per") or "").lower()
        p["per"] = per if per in ("month", "once", "year", "none") else "none"
        inp = next((i for i in intake.get("inputs") or [] if i["id"] == pid), None)
        # the card shows the person's numbers in their unit: the model uses them that way
        per = {"money_per_month": "month", "money_per_year": "year", "money": "once"}.get((inp or {}).get("unit"))
        if per and p["kind"] == "money":
            p["per"] = per
    missing = [pid for pid in used["params"] if pid not in params]
    if missing:
        errors.append("the code uses parameters that are not declared (or have no value): " + ", ".join(missing))
    hm = dm._num(obj.get("horizon_months"))
    if intake.get("horizon_years"):
        hm = intake["horizon_years"] * 12
    horizon = intake.get("comparison_months") or (int(max(12, min(120, round(hm)))) if hm else 60)
    labels = {}
    for e in obj.get("events") or []:
        if isinstance(e, dict) and e.get("id"):
            key = str(e["id"])
            labels[key] = ge.event_display_label(key, dm._text(e.get("label"), 80))
    groups = set(used["pick_groups"])
    event_keys = dict.fromkeys(k for k in used["events"] if k not in groups)
    # A pick may use a dictionary variable, so its declared outcomes can be
    # available before the actual runtime keys are observed by trial().
    event_keys.update(dict.fromkeys(k for k in labels if ":" in k and k.split(":", 1)[0] in groups))
    events = [{"id": k, "label": labels.get(k), "option": "all", "declared": bool(labels.get(k))}
              for k in event_keys]
    input_ids = {i["id"] for i in intake.get("inputs") or []}
    fx_used = [k for k in used["params"] if params.get(k, {}).get("kind") == "fx"]
    if fx_used:
        errors.append("the code uses exchange-rate params (" + ", ".join(fx_used) + "): life.p() already "
                      "converts amounts in other currencies — remove the conversion from the code")
    links, fx_problems = mc.fx_links(params, base, set(used["params"]) | input_ids)
    errors += fx_problems
    params = {k: v for k, v in params.items()
              if k in used["params"] or k in input_ids or k in links.values()}
    for k, v in params.items():
        v["used"] = k in used["params"] or k in links.values()
    answers, ans_errors = clean_answers(obj.get("answers"), params, set(event_keys), intake, groups)
    errors += ans_errors
    answers, answer_issues = bind_answer_requests(answers, params, intake)
    funding_metrics = {}
    funding_durations = {}
    for a in answers:
        if a["how"] != "metric":
            continue
        mid, kind = a["metric"], a.get("funding")
        if mid in funding_metrics and funding_metrics[mid] != kind:
            errors.append(f"metric '{mid}' must use distinct IDs for different funding quantities")
        funding_metrics[mid] = kind
        if a.get("duration_input"):
            funding_durations[mid] = a["duration_input"]
    # what-ifs the model mapped onto its own numbers replace the intake's guesses
    # (the intake only knows the card's inputs: "one small success before" is
    # not "one failure fewer")
    wif = [{"key": a.get("request") or f"ask{i + 1}", "label": a["label"], "change": a["change"], "asked": True,
            **({"request": a["request"]} if a.get("request") else {}),
            **({"key": a["variant_key"]} if a.get("variant_key") else {})}
           for i, a in enumerate(answers) if a["how"] == "what_if"]
    has_requested_what_if = any(a.get("request_kind") == "what_if" for a in answers)
    linked = {r.get("variant_key") for r in intake.get("answer_requests") or []}
    scoped_variants = {a.get("variant_key") for a in answers if a["how"] in ("cash", "metric")}
    card_variants = [v for v in intake.get("variants") or []
                     if (v.get("confirmed") and v["key"] not in linked or v["key"] in scoped_variants)]
    model = {"template": "generic", "kind": "code", "lang": intake.get("lang"),
             "currency": intake.get("currency") or "USD", "summary": intake.get("summary"),
              "horizon_months": horizon, "options": intake["options"], "dimensions": intake["dimensions"],
              "comparison_mode": dm.comparison_mode(intake),
              "cash_overview": dm.cash_flow.has_opening_cash(intake.get("inputs") or []),
             "params": params, "events": events, "code": code, "fx_links": links,
             "shared": {}, "baseline": {o["id"]: {} for o in intake["options"]}, "holdings": [],
             "answers": answers, "metrics": list(dict.fromkeys(a["metric"] for a in answers if a["how"] == "metric")),
             "funding_metrics": {k: v for k, v in funding_metrics.items() if v},
             "funding_durations": funding_durations,
             "answer_issues": answer_issues,
              "variants": wif + card_variants if wif or has_requested_what_if else intake.get("variants") or []}
    if intake.get("zero_cash_return"):
        model["zero_cash_return"] = True
    if errors:
        return None, errors
    errors += trial(model)
    return (None, errors) if errors else (model, [])


def build_cash_schedule(intake):
    """Run a complete cash-only case from stated flows without redrafting them."""
    requests = intake.get("answer_requests") or []
    plan = intake["cash_plan"]
    inputs = {i["id"]: i for i in intake["inputs"]}
    used = {row["input"] for rows in plan["paths"].values() for row in rows}
    used.update(row["at_input"] for rows in plan["paths"].values() for row in rows if row.get("at_input"))
    used.add(plan["opening_input"])
    variants = []
    for r in requests:
        if r["kind"] in dm.cash_flow.CASH_KINDS:
            continue
        if r["kind"] != "what_if" or not r.get("confirmed_change") or not r["confirmed_change"].keys() <= used:
            return None
        variants.append({"q": r["q"], "request": r["id"], "how": "what_if",
                         "label": r["variant_label"], "change": r["confirmed_change"]})
    fixed = [{**inputs[pid], "value": 0, "stated": True} if inputs[pid]["value"] is None else inputs[pid]
             for pid in inputs if pid in used]
    horizon = intake["cash_plan_months"]
    model, _ = assemble({"horizon_months": horizon, "answers": variants},
                        dm.cash_flow.render_schedule(plan, intake["dimensions"][0]["id"]),
                        {**intake, "inputs": fixed}, [])
    if model is not None:
        model["fixed_cash_schedule"] = True
        model["cash_overview"] = True
    return model


ANSWER_HOWS = ("compare", "event", "risks", "metric", "money_difference", "threshold", "what_if", "cannot")


def _answer_request(answer, requests):
    if answer["how"] == "compare":
        return None
    named = next((r for r in requests if r["id"] == answer.get("request")), None)
    if named:
        return named
    q = "".join(answer["q"].casefold().split())
    matches = []
    for r in requests:
        quote = "".join(r["q"].casefold().split())
        if q and quote and (q in quote or quote in q):
            matches.append(r)
    return matches[0] if len(matches) == 1 else None


def clean_answers(raw: Any, params: Dict[str, Dict[str, Any]], events: set,
                  intake: Dict[str, Any], pick_groups=()) -> Tuple[List[Dict[str, Any]], List[str]]:
    """The model's plan for answering each question → (answers, exact errors).
    A reference to something the model does not have is an error to fix."""
    out: List[Dict[str, Any]] = []
    errors: List[str] = []
    for a in raw if isinstance(raw, list) else []:
        if not isinstance(a, dict):
            continue
        how = str(a.get("how") or "").lower()
        q = dm._text(a.get("q"), 200)
        if how not in ANSWER_HOWS or not q:
            continue
        rec: Dict[str, Any] = {"q": q, "how": how}
        if isinstance(a.get("request"), str):
            rec["request"] = a["request"]
        request = _answer_request(rec, intake.get("answer_requests") or [])
        if request and request["kind"] in dm.cash_flow.CASH_KINDS:
            continue
        if how in ("event", "risks"):
            ids = [a.get("event")] if how == "event" else a.get("events")
            if not isinstance(ids, list):
                continue
            valid_ids = []
            for ev in dict.fromkeys(i for i in ids if isinstance(i, str) and i):
                outcomes = sorted(e for e in events if e.startswith(ev + ":"))
                if outcomes:
                    errors.append(f"answer \"{q}\": choose the exact outcome for '{ev}': {', '.join(outcomes)}")
                elif ev in pick_groups:
                    errors.append(f"answer \"{q}\": declare and choose the exact outcome as '{ev}:<outcome>'")
                elif ev not in events:
                    errors.append(f"answer \"{q}\": event '{ev}' is not used in the code (life.event / life.pick key)")
                else:
                    valid_ids.append(ev)
            if not valid_ids:
                continue
            if how == "event":
                rec["event"] = valid_ids[0]
            else:
                rec["events"] = valid_ids[:5]
        elif how == "money_difference":
            options = [o["id"] for o in intake["options"]]
            option, against = a.get("option"), a.get("against")
            if against is None and len(options) == 2 and option in options:
                against = next(o for o in options if o != option)
            if option not in options or against not in options or option == against:
                errors.append(f"answer \"{q}\": choose the option being compared and a distinct reference option")
                continue
            rec.update(option=option, against=against)
        elif how == "metric":
            funding = a.get("funding")
            if funding in mc.FUNDING_KINDS:
                if not request:
                    continue
            mid = dm._sid(a.get("metric"), "")
            dim = next((d for d in intake["dimensions"] if d["id"] == mid), None)
            if dim and dim["kind"] == "measure" and dim.get("unit") == "money" and funding == "spending":
                funding = None
            if not mid or (dim and (dim["kind"] != "measure" or funding)):
                errors.append(f"answer \"{q}\": a metric needs its own id (not a dimension id)")
                continue
            unit = dm._text(a.get("unit"), 24) or "number"
            rec.update(metric=mid, label=dim["label"] if dim else dm._text(a.get("label") or mid, 60),
                       unit=dim["unit"] if dim else unit)
            if dim and dim.get("fixed"):
                rec["fixed"] = True
            if funding in mc.FUNDING_KINDS:
                rec.update(funding=funding, unit="money")
        elif how == "threshold":
            pid = str(a.get("param") or "")
            lo, hi = dm._num(a.get("low")), dm._num(a.get("high"))
            if not params.get(pid, {}).get("used"):
                errors.append(f"answer \"{q}\": threshold param '{pid}' is not a declared param used by the code")
                continue
            p = params[pid]
            lo = p["low"] if lo is None else lo
            hi = p["high"] if hi is None else hi
            if hi <= lo:
                errors.append(f"answer \"{q}\": threshold range for '{pid}' is empty — give low < high")
                continue
            rec.update(param=pid, low=lo, high=hi)
            if a.get("count_basis") in ("previous", "ordinal"):
                rec["count_basis"] = a["count_basis"]
        elif how == "what_if":
            ch = a.get("change") if isinstance(a.get("change"), dict) else {}
            change = {}
            for k, v in ch.items():
                x = dm._num(v)
                if params.get(k, {}).get("used") and x is not None:
                    change[k] = x
                else:
                    errors.append(f"answer \"{q}\": what-if changes '{k}', which is not a declared param used by the code")
            if not change:
                errors.append(f"answer \"{q}\": what-if needs at least one parameter to change")
                continue
            rec.update(change=change, label=dm._text(a.get("label") or q, 60))
        elif how == "cannot":
            rec["why"] = dm._text(a.get("why"), 200)
        out.append(rec)
    if not any(a["how"] == "compare" for a in out):
        out.insert(0, {"q": intake.get("summary") or "", "how": "compare"})
    return out, errors


def _threshold_axis(quote: str, param: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    """Check the quantity when the question names a clear unit and variable."""
    name = f"{param.get('id', '').replace('_', ' ')} {param.get('label', '')}"
    kind = param.get("kind")
    rent = r"月租|房租|租金|\brent(?:al)?\b"
    rate = r"涨幅|增幅|增长率|涨率|\b(?:growth|inflation|increase rate)\b|%"
    rent_question = rf"(?:{rent})[^,，。?？]{{0,12}}(?:涨到|升到|降到|多少|多高)|(?:at what|how high)[^,?.]{{0,20}}(?:{rent})"
    if re.search(rent_question, quote, re.I) and not re.search(rate, quote, re.I):
        return kind == "money" and bool(re.search(rent, name, re.I)) and not re.search(rate, name, re.I), None
    travel = r"出差|\b(?:travel|business trip)\b"
    days = r"天|\bdays?\b"
    if re.search(travel, quote, re.I) and re.search(days, quote, re.I):
        return (kind in ("count", "number", "days") and bool(re.search(travel, name, re.I))
                and bool(re.search(days, name, re.I))), "days"
    return True, None


def bind_answer_requests(answers, params, intake):
    """Bind known questions to their actual quantity before scores go to the report."""
    requests = intake.get("answer_requests") or []
    lang = intake.get("lang") or "en"
    inputs = {i["id"]: i for i in intake.get("inputs") or []}
    bound = {}
    free = []
    for a in answers:
        named = _answer_request(a, requests)
        if named:
            previous = bound.get(named["id"])
            if previous is None or (previous["how"] == "cannot" and a["how"] != "cannot"):
                bound[named["id"]] = a
        else:
            free.append(a)

    cash_requests = [r for r in requests if r["kind"] in dm.cash_flow.CASH_KINDS]
    cash_variant_keys = {r.get("variant_key") for r in cash_requests}
    cash_changes = [v["change"] for v in intake.get("variants") or [] if v["key"] in cash_variant_keys]
    free = [{k: v for k, v in a.items() if k != "request"} for a in free
            if not a.get("funding") and a["how"] not in ("risks", "money_difference")
            and not any(r["q"] in a["q"] or a["q"] in r["q"] for r in cash_requests if a["how"] != "compare")
            and not (a["how"] == "what_if" and a["change"] in cash_changes)]

    results = []
    issues = []
    for r in requests:
        a = bound.get(r["id"]) or {}
        kind = r["kind"]
        if kind in dm.cash_flow.CASH_KINDS:
            if any(d["kind"] == "money" for d in intake.get("dimensions") or []):
                results.append({**r, "how": "cash", "request": r["id"], "request_kind": kind})
            else:
                results.append({"q": r["q"], "how": "cannot", "request": r["id"], "request_kind": kind,
                                "why": dm._lang_lbl(lang, "这道题没有可用于计算的现金账本。",
                                                   "This decision has no cash ledger to answer the question.")})
            continue
        if kind == "count_threshold":
            kind = "threshold"
        duration = r.get("duration_input")
        axis_unit = None
        if kind in mc.FUNDING_KINDS:
            dims = intake.get("dimensions") or []
            dim = next((d for d in dims if d["id"] == a.get("metric")), {})
            has_money_ledger = any(d.get("kind") == "money" for d in dims)
            duration_ok = not duration or duration in params
            if kind == "spending" and (dim.get("measure_kind") == kind or (not has_money_ledger and a.get("unit") == "money")):
                valid = a.get("how") == "metric" and not a.get("funding") and duration_ok
                requirement = "compute total spending as a numeric metric (unit='money') returned by path()"
            else:
                valid = a.get("how") == "metric" and a.get("funding") == kind and duration_ok
                requirement = f'answer with led.funding("{kind}", start, actual_end) from the money ledger'
            if duration:
                requirement += f", bounded by the stated activity duration '{duration}'"
        elif kind == "ordinal_threshold":
            basis = a.get("count_basis")
            lo, hi = dm._num(a.get("low")), dm._num(a.get("high"))
            p = params.get(a.get("param"), {})
            if re.search(r"此前|之前|过往|已尝试|以前|\b(?:prior|previous|past)\b",
                         f"{p.get('id', '').replace('_', ' ')} {p.get('label', '')}", re.I):
                basis = "previous"
                a = {**a, "count_basis": basis}
            valid = (a.get("how") == "threshold" and p.get("kind") == "count" and lo is not None and hi is not None
                     and lo.is_integer() and hi.is_integer() and 0 < hi - lo <= 30
                     and lo >= (1 if basis == "ordinal" else 0) and basis in ("previous", "ordinal"))
            requirement = "sweep the requested count with kind=count, integer bounds and count_basis=previous or ordinal"
        elif kind == "threshold":
            lo, hi = dm._num(a.get("low")), dm._num(a.get("high"))
            p = params.get(a.get("param"), {})
            axis_valid, axis_unit = _threshold_axis(r["q"], p)
            integer = axis_unit == "days" or p.get("kind") == "count"
            valid = (a.get("how") == "threshold" and p and p.get("used")
                     and lo is not None and hi is not None and hi > lo and axis_valid
                     and (not integer or math.ceil(lo) < math.floor(hi)))
            requirement = "sweep the quantity named in the question, in its own unit, with low < high"
        elif kind == "income_forgone":
            valid = a.get("how") == "metric" and a.get("unit") == "money" and not a.get("funding")
            requirement = "compute forgone income as a numeric metric (unit='money') without led.funding"
        elif kind == "metric":
            valid = a.get("how") == "metric" and not a.get("funding")
            requirement = "compute the requested quantity as a numeric metric returned by path()"
        elif kind == "money_difference":
            valid = a.get("how") == "money_difference" and any(
                d["kind"] == "money" for d in intake.get("dimensions") or [])
            requirement = "use how=money_difference with option and against; the engine subtracts their end-of-horizon money ledgers"
        elif kind == "what_if":
            change = a.get("change") or {}
            valid = a.get("how") == "what_if" and bool(change)
            requirement = "answer the requested what-if with how=what_if changing declared used parameter(s)"
            if r.get("confirmed_change"):
                valid = valid and change == r["confirmed_change"] and all(
                    (inputs[k].get("unit") != "ratio" or params[k]["kind"] in ("ratio", "prob"))
                    and (inputs[k].get("unit") not in dm._DURATION_SCALE
                         or inputs[k]["unit"] == params[k]["kind"])
                    and inputs[k].get("currency") == params[k].get("currency")
                    for k in change)
                requirement = f"use exactly the confirmed inputs, units, and targets {r['confirmed_change']} in the what-if and its paths"
            elif r.get("pending_share") is not None:
                valid = valid and len(change) == 1 and all(
                    x == r["pending_share"] and params[k]["kind"] in ("ratio", "prob") for k, x in change.items())
                requirement = f"change only the modeled coverage share to {r['pending_share']:g} using a ratio or probability"
        elif kind == "event":
            valid = a.get("how") == "event"
            requirement = "count the specifically requested event"
        elif kind == "risks":
            valid = a.get("how") == "risks" and bool(a.get("events"))
            requirement = "use how=risks and list the relevant adverse events, with a readable label for each"
        else:
            valid = a.get("how") not in (None, "cannot")
            requirement = "answer the requested question directly"
        if valid:
            answer = {**a, "q": r["q"], "request": r["id"], "request_kind": kind,
                      **{k: r[k] for k in ("options", "variant_key", "scenario_missing") if k in r}}
            if duration:
                answer["duration_input"] = duration
            if axis_unit:
                answer["axis_unit"] = axis_unit
            if kind == "threshold":
                answer.pop("count_basis", None)
            if kind == "what_if" and r.get("variant_label"):
                answer["label"] = r["variant_label"]
            results.append(answer)
            continue
        why = a.get("why") if a.get("how") == "cannot" else None
        if kind == "what_if" and r.get("confirmed_change") and not why:
            why = dm._lang_lbl(lang, "未能按确认的条件、数值和单位完成试算。",
                               "The model could not run the confirmed change in its stated units.")
        why = why or dm._lang_lbl(lang, "模型未能按题目要求的口径计算。", "The model did not compute the requested quantity.")
        results.append({"q": r["q"], "how": "cannot", "request": r["id"], "request_kind": kind, "why": why})
        issues.append({"code": "answer_binding", "label": r["q"],
                       "msg": f"request {r['id']} ({r['q']}): {requirement}, or explicitly explain why it cannot be answered"})
    # Keep a model's original order for free answers; always make room for
    # every typed request even if the draft added many unrequested answers.
    return (free[:max(1, 10 - len(results))] + results), issues


def trial(model: Dict[str, Any]) -> List[str]:
    """Run every option in a few hundred lives, then with each parameter at
    its low and high end. → exact error messages (empty = it runs)."""
    def event_keys(run):
        return {k for life in run["lives"] for o in run["options"] for k in life[o]["_hits"]}

    try:
        sim = ge._simulate(model, TRIAL_LIVES, 11, collect_funding=True)
    except mc.CodeModelError as e:
        return [f"the code fails when run: {e}"]
    for d in model["dimensions"]:
        if d.get("fixed") and any(
                any(not math.isclose(life[oid][d["id"]], sim["lives"][0][oid][d["id"]], rel_tol=1e-9, abs_tol=1e-9)
                    for life in sim["lives"]) for oid in sim["options"]):
            return [f"fixed measure '{d['id']}' varies across lives. Compute it from the stated amounts and rules only."]
    # A scenario-only metric may have no value in the baseline paths.
    answers = model.get("answers") or []
    baseline_metrics = {a["metric"] for a in answers if a["how"] == "metric"
                        and not a.get("variant_key") and not a.get("scenario_missing")}
    seen = {k for l in sim["lives"] for o in sim["options"] for k in (l[o].get("_metrics") or {})}
    missing = sorted(baseline_metrics - seen)
    if missing:
        return [f"path() never returns the metric(s) {', '.join(missing)} that \"answers\" relies on — "
                f"return them next to the dimensions, e.g. {{\"money\": led, \"{missing[0]}\": value}}"]
    observed_events = event_keys(sim)
    probes = {}
    for pid, p in model["params"].items():
        if not p.get("used") or p["high"] <= p["low"]:
            continue
        for x in (p["low"], p["high"]):
            probes[((pid, x),)] = f"{pid} = {x:g}"
    for a in answers:
        if a["how"] == "threshold":
            for x in (a["low"], a["high"]):
                probes[((a["param"], x),)] = f"{a['param']} = {x:g}"
        elif a["how"] == "what_if":
            probes.setdefault(tuple(sorted(a["change"].items())), f"running the what-if {a['change']}")
    scoped = {a["variant_key"] for a in answers if a["how"] in ("metric", "cash") and a.get("variant_key")}
    for v in model.get("variants") or []:
        if v.get("key") in scoped and v["change"].keys() <= model["params"].keys():
            probes.setdefault(tuple(sorted(v["change"].items())), f"running scenario {v['label']}")
    for fixed, description in probes.items():
        try:
            observed_events.update(event_keys(ge._simulate(model, 30, 13, fixed=dict(fixed))))
        except mc.CodeModelError as e:
            return [f"the code fails when {description}: {e}"]
    known = {e["id"] for e in model["events"]}
    model["events"].extend({"id": k, "label": None, "option": "all", "declared": False}
                           for k in sorted(observed_events - known))
    return []


# ──────────────────────────────────────────────────────────── the tests ──

def _means(model, fixed=None, lives=PROBE_LIVES) -> Dict[str, Dict[str, float]]:
    sim = ge._simulate(model, lives, 17, fixed=fixed)
    return {o: {d["id"]: sum(l[o][d["id"]] for l in sim["lives"]) / len(sim["lives"]) for d in model["dimensions"]}
            for o in sim["options"]}


def _moved(a: Dict[str, Dict[str, float]], b: Dict[str, Dict[str, float]]) -> bool:
    return any(abs(b[o][d] - a[o][d]) > 1e-6 * max(1.0, abs(a[o][d])) for o in a for d in a[o])


def _cash_runs_out(model: Dict[str, Any], lives: int = 150) -> List[Tuple[str, float, float]]:
    """Options with a material cash shortfall lasting at least three months
    in a quarter of lives or more → [(option, share, typical shortfall)]."""
    rng = random.Random(23)
    fn = ge.compiled(model)
    opts = [o["id"] for o in model["options"]]
    lows: Dict[str, List[float]] = {o: [] for o in opts}
    for _ in range(lives):
        draws, ev = ge._draw_life(model, rng)
        for o in opts:
            r = mc.run_path(fn, model, o, draws, int(ev["__seed__"][1]), probe=True, collect_funding=False)
            lows[o].append(r.get("_cash_shortfall", 0.0))
    out = []
    for o, xs in lows.items():
        neg = sorted(x for x in xs if x < 0)
        if xs and len(neg) / len(xs) >= 0.25:
            out.append((o, len(neg) / len(xs), neg[len(neg) // 2]))
    return out


def check_items(model: Dict[str, Any], intake: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Behaviour tests on a model that runs → [{code, label, msg}]."""
    try:
        return _check_items(model, intake)
    except Exception as e:  # noqa: BLE001 — a test bug must not fail the run
        import logging
        logging.getLogger(__name__).warning(f"code checks skipped: {type(e).__name__}: {e}")
        return []


_MONTHLY_CALLS = {"monthly", "invest_monthly"}


def monthly_misuse(code: str, per: Dict[str, str], duration_units=None) -> List[str]:
    """Params declared per year / one-off that go into led.monthly(...) as a
    monthly amount: a yearly living cost charged every month is 12x too much.
    A yearly amount must be divided; a one-off amount may also be a unit
    price times a count (per-day boarding × days a month), so only the bare
    amount is flagged. Follows one level of `x = <expr>` aliases."""
    import ast
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []

    def reads(node):
        """{param id: "bare" | "mul"} read in node and not divided."""
        out: Dict[str, str] = {}

        def put(pid, kind):
            if out.get(pid) != "bare":
                out[pid] = kind

        def walk(n, divided, mul):
            if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Div, ast.FloorDiv)):
                walk(n.left, True, mul)
                walk(n.right, divided, mul)
                return
            if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mult):
                walk(n.left, divided, True)
                walk(n.right, divided, True)
                return
            if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "p"
                    and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str)):
                if not divided:
                    put(n.args[0].value, "mul" if mul else "bare")
                return
            if isinstance(n, ast.Name) and n.id in alias and not divided:
                for pid, kind in alias[n.id].items():
                    put(pid, "mul" if mul else kind)
                return
            for c in ast.iter_child_nodes(n):
                walk(c, divided, mul)
        walk(node, False, False)
        return out

    alias: Dict[str, Dict[str, str]] = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            ids = reads(n.value)
            if ids:
                alias[n.targets[0].id] = ids
    time_slots = {"cash": ("amount", "at"), "monthly": ("amount", "start", "end"),
                  "event": ("key", "prob", "start", "end"), "pick": ("key", "outcomes", "at"),
                  "funding": ("kind", "start", "end"), "asset": ("label", "value", "growth", "at"),
                  "loan": ("label", "principal", "rate", "payment", "term", "at"),
                  "cash_at": ("at",)}
    timings = {"start", "end", "at", "term"}
    duration_units = duration_units or {}
    bad: List[str] = []
    for n in ast.walk(tree):
        if duration_units and isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
            slots = time_slots.get(n.func.attr, ())
            timed = [value for name, value in zip(slots, n.args) if name in timings]
            timed.extend(arg.value for arg in n.keywords if slots and arg.arg in timings)
            for value in timed:
                for pid, form in reads(value).items():
                    if form == "bare" and pid in duration_units and pid not in bad:
                        bad.append(pid)
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in _MONTHLY_CALLS
                and n.args):
            amount = n.args[1] if n.func.attr == "invest_monthly" and len(n.args) > 1 else n.args[0]
            for pid, kind in reads(amount).items():
                hit = per.get(pid) == "year" or (per.get(pid) == "once" and kind == "bare")
                if hit and pid not in bad:
                    bad.append(pid)
    return bad


def _cost_added_positively(code: str, pid: str) -> bool:
    """True when `pid` appears with a positive sign in a ledger cash/monthly flow."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return True

    def signed_reads(node, alias: Dict[str, Dict[str, set]], sign: int = 1) -> Dict[str, set]:
        out: Dict[str, set] = {}

        def add(k: str, s: int) -> None:
            out.setdefault(k, set()).add(s)

        def walk(n, sgn: int):
            if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
                walk(n.operand, -sgn)
                return
            if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.UAdd):
                walk(n.operand, sgn)
                return
            if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Sub):
                walk(n.left, sgn)
                walk(n.right, -sgn)
                return
            if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
                walk(n.left, sgn)
                walk(n.right, sgn)
                return
            if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mult):
                walk(n.left, sgn)
                walk(n.right, sgn)
                return
            if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Div, ast.FloorDiv)):
                walk(n.left, sgn)
                return
            if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "p"
                    and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str)):
                add(n.args[0].value, sgn)
                return
            if isinstance(n, ast.Name) and n.id in alias:
                for p, sgns in alias[n.id].items():
                    for ps in sgns:
                        add(p, sgn * ps)
                return
            for c in ast.iter_child_nodes(n):
                walk(c, sgn)

        walk(node, sign)
        return out

    alias: Dict[str, Dict[str, set]] = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            reads = signed_reads(n.value, alias)
            if reads:
                alias[n.targets[0].id] = reads
    for n in ast.walk(tree):
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                and n.func.attr in ("cash", "monthly")):
            amount = n.args[0] if n.args else next((k.value for k in n.keywords if k.arg == "amount"), None)
            if amount is not None and 1 in signed_reads(amount, alias).get(pid, set()):
                return True
    return False


def _earlier_income_explains_gain(model, money, option, pid, lo, hi) -> bool:
    """Prove the exception with paired ledgers, only for a cost that appears to raise net worth."""
    fn = ge.compiled(model)
    rngs = [random.Random(17), random.Random(17)]
    witnessed = False
    for _ in range(24):
        ledgers = []
        for rng, value in zip(rngs, (lo, hi)):
            draws, events = ge._draw_life(model, rng, {pid: value})
            life = mc.Life(draws, int(events["__seed__"][1]), model["horizon_months"], option, fx=model.get("fx_links"))
            try:
                ledger = fn(life, option).get(money)
            except Exception:
                return False
            if not isinstance(ledger, mc.Ledger):
                return False
            ledgers.append(ledger)
        before, after = ledgers
        if after.net() <= before.net() + 1e-6 * max(1, abs(before.net())):
            continue
        if before.a != after.a or before.d != after.d:
            return False
        old_flows, new_flows = list(before.flows), list(after.flows)
        for flow in before.flows:
            if flow in new_flows:
                old_flows.remove(flow)
                new_flows.remove(flow)
        credits_before = [flow for flow in old_flows if flow[1] > 0]
        credits_after = [flow for flow in new_flows if flow[1] > 0]
        if len(credits_before) != 1 or len(credits_after) != 1:
            return False
        job_lo, job_hi = credits_before[0], credits_after[0]
        if (job_lo[0] != "S" or job_hi[0] != "S" or job_lo[1] != job_hi[1]
                or job_lo[3:] != job_hi[3:] or job_hi[2] >= job_lo[2]):
            return False
        moved_by = job_lo[2] - job_hi[2]
        debits_before = [flow for flow in old_flows if flow[1] < 0]
        debits_after = [flow for flow in new_flows if flow[1] < 0]
        if len(debits_before) != 1 or len(debits_after) != 1:
            return False
        cost_lo, cost_hi = debits_before[0], debits_after[0]
        if not (cost_lo[0] == cost_hi[0] == "S" and cost_hi[1] < cost_lo[1] < 0
                and cost_lo[2] == cost_hi[2] and cost_hi[3] <= job_hi[2]
                and abs(cost_lo[3] - cost_hi[3] - moved_by) < 1e-6):
            return False
        witnessed = True
    return witnessed


def _check_items(model: Dict[str, Any], intake: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = list(model.get("answer_issues") or [])

    def add(code, label, msg, question=None, **details):
        item = {"code": code, "label": label, "msg": msg, **details}
        if question:
            item["question"] = question
        out.append(item)

    P = model["params"]
    money = next((d["id"] for d in model["dimensions"] if d["kind"] == "money"), None)
    H = float(model["horizon_months"])
    shared = intake.get("shared_conditions") or []
    input_by_id = {i["id"]: i for i in intake.get("inputs") or []}
    for i in intake.get("inputs") or []:
        if i["id"] not in P or not P[i["id"]].get("used"):
            if i.get("unit") in ("money", "money_per_month", "money_per_year", "ratio"):
                add("unused_input", i["label"], f"the person's number \"{i['label']}\" ({i['id']}) is never "
                    f"used in the code — it must affect the path(s) it belongs to")
    for e in model["events"]:
        if not e.get("declared"):
            add("event_undeclared", e["id"], f"Event \"{e['id']}\" needs a reader-facing label — "
                f"add its exact id and a natural-language description to \"events\"; keep the key out of the label")
    if money and not re.search(r"\.(loan|buy)\s*\(", model["code"]):
        for pid, p in P.items():
            if p.get("used") and p.get("role") == "debt":
                add("debt_not_on_ledger", p["label"], f"\"{p['label']}\" ({pid}) is a debt but no led.loan / "
                    f"led.buy is on the ledger — its payments and what is still owed at the end are missing "
                    f"(an existing debt is led.loan(..., at=0) with its balance and remaining term)")
                break
    per = {pid: p.get("per") for pid, p in P.items() if p.get("kind") == "money"}
    duration_units = {i["id"]: i["unit"] for i in input_by_id.values() if i["unit"] in ("days", "weeks", "years")}
    misused = monthly_misuse(model["code"], per, duration_units)
    for pid in misused:
        p = P[pid]
        if pid in duration_units:
            fixes = {"days": "divide by 30", "weeks": "multiply by 7/30", "years": "multiply by 12"}
            message = (f"\"{p['label']}\" ({pid}) is in {duration_units[pid]}, but ledger and event times are in months. "
                       f"{fixes[duration_units[pid]].capitalize()} before passing the time to those methods.")
            affected = [a["q"] for a in model.get("answers") or [] if pid in (a.get("change") or {})]
            for q in affected or [None]:
                add("confirmed_condition", p["label"], message, q)
            continue
        unit = "a YEARLY amount" if p["per"] == "year" else "a ONE-OFF amount"
        use = ("divide it by 12 inside led.monthly" if p["per"] == "year"
               else "led.cash / led.invest / led.buy it once (or spread it: amount / months)")
        issue = "confirmed_condition" if input_by_id.get(pid, {}).get("frequency") == "once" else "wrong_unit"
        add(issue, p["label"], f"\"{p['label']}\" ({pid}) is {unit}, but led.monthly charges it every "
            f"month as it is — {use}")
    probe_cache = {}

    def means(fixed=None):
        key = tuple(sorted((fixed or {}).items()))
        if key not in probe_cache:
            probe_cache[key] = _means(model, fixed)
        return probe_cache[key]

    extra_probes: Dict[str, List[Tuple[float, float]]] = {}
    scenarios: Dict[str, List[Dict[str, float]]] = {}
    for a in model.get("answers") or []:
        if a["how"] == "threshold":
            lo, hi = float(a["low"]), float(a["high"])
            mid = (lo + hi) / 2
            if P[a["param"]]["kind"] == "count" or a.get("axis_unit") == "days":
                mid = round(mid)
            extra_probes.setdefault(a["param"], []).extend([(lo, hi), (lo, mid)])
        elif a["how"] == "what_if":
            for k in a["change"]:
                scenarios.setdefault(k, []).append(a["change"])
    uses_stopping = bool(re.search(r"\.(runway|cash_at)\s*\(", model["code"]))

    # one probe per parameter: move it and see what moves
    for pid, p in P.items():
        if not p.get("used"):
            continue
        lo, hi = (p["low"], p["high"]) if p["high"] > p["low"] else (p["value"] * 0.8, p["value"] * 1.2)
        if lo == hi and pid in extra_probes:
            x0, x1 = extra_probes[pid][0]
            lo, hi = min(x0, x1), max(x0, x1)
        if lo == hi:
            continue
        a, b = means({pid: lo}), means({pid: hi})
        moved = any(abs(b[o][d] - a[o][d]) > 1e-9 * max(1.0, abs(a[o][d])) for o in a for d in a[o])
        if not moved and pid in extra_probes:
            for x0, x1 in extra_probes[pid]:
                x_lo, x_hi = min(x0, x1), max(x0, x1)
                pa, pb = means({pid: x_lo}), means({pid: x_hi})
                if any(abs(pb[o][d] - pa[o][d]) > 1e-9 * max(1.0, abs(pa[o][d])) for o in pa for d in pa[o]):
                    lo, hi, a, b = x_lo, x_hi, pa, pb
                    moved = True
                    break
        if not moved:
            if not any(_moved(means({**change, pid: lo}), means(change))
                       or _moved(means({**change, pid: hi}), means(change)) for change in scenarios.get(pid, [])):
                add("no_effect", p["label"], f"\"{p['label']}\" ({pid}) changes nothing when moved from {lo:g} to "
                    f"{hi:g} — it is read but never affects a result")
            continue
        if not money:
            continue
        dx = hi - lo
        if p["kind"] == "money" and shared:
            names = f"{p['label']} {pid.replace('_', ' ')}".casefold()
            relative = re.search(r"差[额價价]|额外|溢价|\b(?:difference|differential|surcharge|extra)\b", names)
            deltas = [b[o][money] - a[o][money] for o in a]
            for condition in shared:
                if condition["subject"] != p.get("condition_subject") and condition["subject"].casefold() not in names:
                    continue
                equal_effect = max(deltas) - min(deltas) <= max(0.1, max(abs(x) for x in deltas) * 0.01)
                if not equal_effect or relative and (p["low"] or p["high"]):
                    add("confirmed_condition", condition["q"],
                        f"the person said \"{condition['q']}\". Apply {condition['subject']} equally to every "
                        f"option; {p['label']} ({pid}) introduces an option-specific difference")
                    break
        fx = (model.get("fx_links") or {}).get(pid)
        if fx:                              # moves net worth in the main currency
            dx *= P[fx]["value"]
        # A wrong sign moves net worth by about the amount itself (rent added
        # instead of subtracted: +rent × months). Financing terms move it only
        # by an interest difference (a bigger down payment means a smaller
        # loan), so a sign test fires only on a first-order move.
        span = {"month": H, "year": H / 12.0}.get(p.get("per"), 1.0)
        first_order = 0.3 * abs(dx) * span
        for o in a:
            dm_ = b[o][money] - a[o][money]
            tol = max(1e-6 * max(1.0, abs(a[o][money])), first_order)
            if p.get("role") == "income" and dm_ < -tol:
                add("income_lowers_money", p["label"], f"raising the income \"{p['label']}\" ({pid}) LOWERS "
                    f"net worth on option {o} — it is subtracted somewhere")
                break
            if p.get("role") == "cost" and dm_ > tol:
                if (not uses_stopping or _cost_added_positively(model["code"], pid)
                        or not _earlier_income_explains_gain(model, money, o, pid, lo, hi)):
                    add("cost_raises_money", p["label"], f"raising the cost \"{p['label']}\" ({pid}) RAISES net "
                        f"worth on option {o} — check the sign of the payment and what changes on this path")
                break
            if p.get("per") == "month" and p.get("role") in ("income", "cost") and abs(dx) > 0:
                ratio = abs(dm_) / (abs(dx) * H)
                if ratio > 1.8:
                    add("counted_twice", p["label"], f"\"{p['label']}\" ({pid}) moves net worth on option {o} "
                        f"{ratio:.1f}x as much as {H:.0f} months of it can — it is counted more than once")
                    break
            # a yearly or one-off amount used as if it were monthly moves net
            # worth ~12x (or ~H x) what it can: the card label and the code disagree
            # (one-off amounts are left to the code check: a price per m² times the
            # area legitimately moves net worth ~100x its own size)
            if p.get("per") == "year" and p.get("kind") == "money" and abs(dx) > 0 and pid not in misused:
                ratio = abs(dm_) / (abs(dx) * H / 12.0)
                if ratio > 4:
                    add("wrong_unit", p["label"], f"\"{p['label']}\" ({pid}) is a YEARLY amount, but it moves net "
                        f"worth on option {o} {ratio:.0f}x as much as that — it is used as a monthly amount; "
                        f"divide it by 12 in led.monthly, or led.cash it once a year")
                    break
    # the answers: a what-if or a threshold that moves nothing answers nothing
    for a in model.get("answers") or []:
        if a["how"] == "what_if":
            unchanged_user_input = all(P[k].get("source_kind") == "user" and P[k]["value"] == v
                                       for k, v in a["change"].items())
            if not unchanged_user_input and not _moved(means(), means(a["change"])):
                add("what_if_no_effect", a["label"], f"the what-if \"{a['label']}\" ({a['change']}) changes no "
                    f"result — the question \"{a['q']}\" gets no answer; make those numbers drive the paths", a["q"])
        elif a["how"] == "threshold":
            pid, lo, hi = a["param"], a["low"], a["high"]
            lo_m, hi_m = means({pid: lo}), means({pid: hi})
            mid = (lo + hi) / 2
            if P[pid]["kind"] == "count" or a.get("axis_unit") == "days":
                mid = round(mid)
            if not _moved(lo_m, hi_m) and not _moved(lo_m, means({pid: mid})):
                add("threshold_no_effect", P[a["param"]]["label"], f"\"{a['q']}\" is answered by sweeping "
                    f"{a['param']} from {a['low']:g} to {a['high']:g}, but that changes no result — the outcome "
                    f"must depend on it", a["q"])
    if money:
        for o, share, low in _cash_runs_out(model):
            label = next((x["label"] for x in model["options"] if x["id"] == o), o)
            add("cash_negative", label, f"on option {o} cash is materially negative for at least three months "
                f"in {share:.0%} of lives (typically down to {low:,.0f}), including any cash borrowed; model what "
                f"happens before cash runs out (led.runway → stop / take a job / cut costs, or explicitly model "
                f"available credit and repayment with led.loan(..., cash=True))",
                option=o, share=share, typical_shortfall=low)
    # results that never vary / options that never differ / raw scores out of range
    sim = ge._simulate(model, PROBE_LIVES, 19)
    lives = sim["lives"]
    if money:
        for o in model["options"]:
            xs = sorted(l[o["id"]][money] for l in lives)
            if abs(xs[int(0.9 * (len(xs) - 1))] - xs[int(0.1 * (len(xs) - 1))]) <= max(1.0, abs(xs[len(xs) // 2]) * 1e-4):
                add("money_fixed", o["label"], f"the money of \"{o['label']}\" is the same in every simulated "
                    f"life — a real uncertainty of that path is missing")
    # what the code itself returns (before the engine's person-to-person
    # variation on scores)
    opts = [o["id"] for o in model["options"]]
    fn = ge.compiled(model)
    rng = random.Random(23)
    raws = []
    for _ in range(100):
        draws, ev = ge._draw_life(model, rng)
        raws.append({o: mc.run_path(fn, model, o, draws, int(ev["__seed__"][1]), collect_funding=False) for o in opts})
    dims = [d["id"] for d in model["dimensions"]]
    if len(opts) > 1 and all(r[opts[0]][d] == r[o][d] for r in raws for o in opts[1:] for d in dims):
        add("options_identical", "", "every option gives exactly the same results — the code never "
            "distinguishes the options")
    # Month 0: buying, paying off, borrowing to buy and investing are swaps —
    # holdings change, net worth does not. When two options open with
    # different holdings AND a net worth that moved by a large part of that
    # difference, something is owned or owed without the matching payment
    # (a fund nobody paid for, the same loan taken twice). Fees and other
    # real one-off costs move net worth by a small part only.
    if money and raws and all("_open" in r[o] for r in raws for o in opts):
        n = len(raws)
        op = {o: {k: sum(r[o]["_open"][k] for r in raws) / n for k in ("net", "assets", "debts")} for o in opts}
        ref = opts[0]
        for o in opts[1:] + [ref]:
            if o == ref:
                continue
            dh = max(abs(op[o]["assets"] - op[ref]["assets"]), abs(op[o]["debts"] - op[ref]["debts"]))
            dn = op[o]["net"] - op[ref]["net"]
            if dh > 1.0 and abs(dn) > 0.5 * dh:
                richer, poorer = (o, ref) if dn > 0 else (ref, o)
                lab = next(x["label"] for x in model["options"] if x["id"] == richer)
                lab2 = next(x["label"] for x in model["options"] if x["id"] == poorer)
                add("money_from_nowhere", lab, f"at month 0 \"{lab}\" ({richer}) is already {abs(dn):,.0f} richer "
                    f"than \"{lab2}\" ({poorer}) although the decision only swaps money for holdings — an asset owned "
                    f"without paying (cash → led.invest / led.invest_monthly; loan → led.buy) or a debt counted twice "
                    f"(one loan per debt per path)")
    scores = [d["id"] for d in model["dimensions"] if d["kind"] == "score"]
    bad = sum(1 for r in raws for o in opts if any(not (-0.5 <= r[o][d] <= 10.5) for d in scores))
    if scores and bad > 0.05 * len(raws) * len(opts):
        add("score_range", "", "score dimensions return values outside 0-10 in many lives — return a 0-10 level")
    return out


# Findings the model is told about but the reader is not: they cannot change
# a result (a parameter with no effect is, by test, irrelevant) — after the
# last round they are tidied up instead of reported.
SILENT = {"no_effect", "event_undeclared"}


def reader_items(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [i for i in items if i["code"] not in SILENT]


def tidy(model: Dict[str, Any], items: List[Dict[str, Any]]) -> None:
    """Parameters that change nothing leave the tables and the sweeps (the
    code still reads them)."""
    no_eff = {re.search(r"\((\w+)\)", i["msg"]).group(1) for i in items
              if i["code"] == "no_effect" and re.search(r"\((\w+)\)", i["msg"])}
    for pid in no_eff:
        if pid in model["params"]:
            model["params"][pid]["used"] = False
            model["params"][pid]["no_effect"] = True
    unanswered = {i["question"]: i for i in items if i.get("question")}
    for a in model.get("answers") or []:
        if a["q"] in unanswered:
            a["how"] = "cannot"
            a["why"] = dm.problem_text(unanswered[a["q"]], model.get("lang") or "en")
    model["variants"] = [
        v for v in model.get("variants") or []
        if not any(a["q"] in unanswered and a.get("change") == v.get("change")
                   for a in model.get("answers") or [])
    ]


def problem_text(item: Dict[str, str], lang: str) -> str:
    return dm.problem_text(item, lang)     # texts live in decision_model.PROBLEM_TEXT


# ───────────────────────────────────────────────────────────── the loop ──

def speed_hint(model: Dict[str, Any]) -> Optional[str]:
    """Not a modelling error (never shown to the reader), but slow code makes
    every run slower: a hint for the next draft or review."""
    try:
        sim = ge._simulate(model, 50, 29)
        ops = sum(l[o]["_ops"] for l in sim["lives"] for o in sim["options"]) / (50 * len(sim["options"]))
    except Exception:  # noqa: BLE001
        return None
    if ops > 80:
        return (f"SPEED: each option makes ~{ops:.0f} toolkit calls per life — replace month-by-month loops by "
                f"led.monthly(amount, start, end, growth=...) (one call per period).")
    return None


def _diagnostics(model: Dict[str, Any]) -> Dict[str, Any]:
    sim = ge._simulate(model, 600, ge.DEFAULT_SEED)
    r = ge._summarise(model, sim, ge._norm_consts(model, sim["lives"]))
    out = {}
    for o in model["options"]:
        po = r["per_option"][o["id"]]
        lab = {e["id"]: e["label"] for e in model["events"]}
        out[o["label"]] = {
            "best_overall_share": round(po["p_best"], 3),
            **{d["label"]: {k: round(po["dims"][d["id"]][k], 2) for k in ("p10", "p50", "p90")}
               for d in model["dimensions"]},
            "events_happen": {lab.get(k) or k: round(v, 3) for k, v in po["event_rates"].items()},
            **({"money_parts_mean": {k: round(v) for k, v in po["money_parts"].items()}}
               if po.get("money_parts") else {}),
        }
    return out


def _decl(model: Dict[str, Any]) -> Dict[str, Any]:
    return {"horizon_months": model["horizon_months"],
            "params": [{k: p.get(k) for k in ("id", "label", "kind", "role", "per", "currency", "condition_subject",
                                             "value", "low", "high", "rationale")
                        if k not in ("currency", "condition_subject") or p.get(k)}
                       for p in model["params"].values()],
            "events": [{"id": e["id"], "label": e["label"]} for e in model["events"]],
            "answers": model.get("answers") or []}


def build_code_model(question: str, intake: Dict[str, Any], world_brief: str, ev_text: str,
                     sources: List[Dict[str, Any]], complete_fn: CompleteFn) -> Dict[str, Any]:
    intake = {**intake, "answer_requests": dm.answer_requests(
        question, intake.get("answer_requests"), intake.get("inputs"), intake.get("variants"), intake.get("options"))}
    lang = intake.get("lang") or "en"
    user = _user(question, intake, world_brief, ev_text)
    cands: List[Dict[str, Any]] = []
    trace: List[Dict[str, Any]] = []

    def add(m, changes, stage):
        items = check_items(m, intake)
        c = {"model": m, "items": items, "changes": changes, "stage": stage}
        cands.append(c)
        trace.append({"stage": stage, "problems": len(items)})
        return c

    # 1) draft and fix until it runs (≤ 4 calls)
    convo = user
    last_err: List[str] = []
    for attempt in range(4):
        try:
            reply = complete_fn(_sys(lang), convo)
        except Exception as e:  # noqa: BLE001
            last_err = [f"model call failed: {e}"]
            continue
        obj, code, _ = parse_reply(reply)
        m, errs = assemble(obj, code, intake, sources)
        if m is None:
            last_err = errs
            trace.append({"stage": f"draft {attempt + 1}", "errors": errs[:3]})
            convo = (user + "\n\nYour previous reply:\n" + (reply or "")[:6000]
                     + "\n\nIt could not be used:\n- " + "\n- ".join(errs[:6])
                     + "\nFix exactly these and write both blocks again.")
            continue
        add(m, [], f"draft {attempt + 1}")
        break
    if not cands:
        raise CodeBuildError("the model code never ran: " + "; ".join(last_err[:4]))

    # 2) review the best candidate (≤ 2 rounds), with the test findings; a
    #    reviewed version that does not run gets its error back once
    def score(c):
        shown = reader_items(c["items"])
        return (sum(i["code"] == "confirmed_condition" for i in shown),
                sum(i["code"] == "answer_binding" for i in shown),
                sum(i["code"] == "cash_negative" for i in shown), len(shown), len(c["items"]))

    cur = min(cands, key=score)
    retry_err: List[str] = []
    for i in range(3):
        if i == 2 and not retry_err:
            break
        try:
            diag = _diagnostics(cur["model"])
            known = [x["msg"] for x in cur["items"]]
            hint = speed_hint(cur["model"])
            if hint:
                known.append(hint)
            u = (f"Question:\n{question}\n\n"
                 + ("AUTOMATIC TESTS FOUND — these MUST be fixed in the code:\n- " + "\n- ".join(known) + "\n\n"
                    if known else "")
                 + f"OPTIONS: {json.dumps(intake['options'], ensure_ascii=False)}\n"
                 f"DIMENSIONS: {json.dumps(intake['dimensions'], ensure_ascii=False)}\n"
                 f"INPUTS: {json.dumps(intake.get('inputs') or [], ensure_ascii=False)}\n\n"
                 f"SHARED CONDITIONS: {json.dumps(intake.get('shared_conditions') or [], ensure_ascii=False)}\n\n"
                 f"TYPED REQUESTS: {json.dumps(intake.get('answer_requests') or [], ensure_ascii=False)}\n\n"
                 f"DECLARATIONS:\n```json\n{json.dumps(_decl(cur['model']), ensure_ascii=False)}\n```\n"
                 f"CODE:\n```python\n{cur['model']['code']}\n```\n\n"
                 f"QUICK SIMULATION (600 lives, per option):\n{json.dumps(diag, ensure_ascii=False)}\n\n"
                 + (("YOUR LAST CORRECTED VERSION COULD NOT RUN:\n- " + "\n- ".join(retry_err)
                     + "\nCorrect again, within the toolkit rules.\n\n") if retry_err else "")
                 + "Write the fix lines, then both blocks.")
            obj, code, changes = parse_reply(complete_fn(_review_sys(lang), u))
            m, errs = assemble(obj, code, intake, sources)
        except Exception as e:  # noqa: BLE001
            trace.append({"stage": f"review {i + 1}", "errors": [str(e)[:200]]})
            break
        if m is None:
            trace.append({"stage": f"review {i + 1}", "errors": errs[:3]})
            if retry_err:
                break
            retry_err = errs[:4]
            continue
        retry_err = []
        add(m, cur["changes"] + changes, f"review {i + 1}")
        cur = min(reversed(cands), key=score)
        if not cur["items"]:
            break
    win = min(reversed(cands), key=score)
    model = win["model"]
    tidy(model, win["items"])
    shown = reader_items(win["items"])
    model["review_changes"] = list(dict.fromkeys(win["changes"]))[:12]
    model["open_problems"] = [i["msg"] for i in shown]
    model["open_problem_items"] = shown
    model["model_notes"] = [i["msg"] for i in win["items"] if i["code"] in SILENT]
    model["build_trace"] = trace
    model["sources"] = sources
    model["validation_notes"] = []
    return model
