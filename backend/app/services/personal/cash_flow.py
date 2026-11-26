"""Cash questions and fully specified cash schedules from a decision card."""

import re


_PATTERNS = {
    "cash_zero_month": r"(?:现金|存款|储蓄|资金|余额)[^，。？?]{0,12}(?:为零|归零|见底|用完|撑(?:多久|几个月))|(?:cash|savings|balance)\s+(?:hits? zero|runs? out|last)",
    "cash_first_missed": r"无法(?:足额)?支付|付不[起出]|(?:第一次|首次)[^，。？?]{0,8}(?:欠付|断供)|(?:first|when)[^,.?!]{0,30}(?:miss a payment|cannot pay|can.t pay)",
    "cash_unpaid": r"缺口(?:有|是)?多少|(?:还|共|总共)?差多少钱|(?:how (?:big|much)[^,.?!]{0,24}shortfall|how much[^,.?!]{0,16}short)",
    "cash_can_pay": r"能(?:否|不能)[^，。？?]{0,12}(?:付完|付清|支付完|撑完)|(?:can|could)\s+[^,.?!]{0,25}(?:cover all (?:costs|payments)|pay (?:for|all)|afford the full)",
    "cash_min": r"(?:现金|存款|余额)[^，。？?]{0,8}(?:最低|最少)[^，。？?]{0,8}多少|\b(?:minimum|lowest)\s+(?:cash|cash balance|liquid savings)\b",
    "cash_end": r"(?:现金|存款)(?:余额)?[还能会有为是剩余下约\s]{0,8}多少|(?:剩|还有)多少(?:现金|存款)|(?:cash|cash balance|liquid savings)[^,.?!]{0,24}(?:left|remain)|how much cash",
}
CASH_KINDS = tuple(_PATTERNS)
_CASH_PATTERNS = {kind: re.compile(pattern, re.I) for kind, pattern in _PATTERNS.items()}
_ASK_WHEN = re.compile(r"几月|几个月|哪[一几]?[个月期]|何时|什么时候|多久|(?:when|what month|how (?:long|many months))", re.I)
_MONTH = re.compile(r"第\s*(\d+)\s*个?月(?:末|月底)?|\bmonth\s+(\d+)\b", re.I)
_PAYMENT_MONTH = re.compile(
    r"第\s*(\d+)\s*个?月\s*(初|月初|末|月底)|\b(start|beginning|end) of month\s+(\d+)\b", re.I)
_OPTION = re.compile(r"(?:方案|选项)\s*([A-D1-4])|(?:option|plan)\s*([A-D1-4])\b", re.I)
_CLAUSES = re.compile(r"[^，,、。！？!?；;\n]+")
_SENTENCES = re.compile(r"[^。！？!?；;\n]+")
_HYPOTHETICAL = re.compile(r"如果|假如|再试算|若(?:是|把)|\b(?:what if|if|suppose)\b", re.I)
_CLOSED = re.compile(r"(?:无|没有|不计[^。！？!?]{0,30})其他(?:收支|现金流|收入[^。！？!?]{0,8}支出)|"
                     r"\b(?:no other|only (?:the following|these))\s+cash flows?\b", re.I)
_ZERO_RETURN = re.compile(r"(?:不计|不考虑|没有|无|为零|为0)[^。！？!?]{0,18}(?:利息|投资收益)|"
                          r"(?:利息|投资收益)[^。！？!?]{0,12}(?:为零|为0)|"
                          r"\b(?:no|zero|ignore|exclude)\b[^.!?]{0,25}\b(?:interest|returns?)\b", re.I)
_EVEN = re.compile(r"均匀|平均|等额|\b(?:evenly|equal(?:ly)?|spread)\b", re.I)
_MONTHS = re.compile(r"(?:比较|对比|只看|观察|考察)\s*(?:未来|接下来|今后)?\s*(\d+)\s*个?月|"
                     r"\b(?:compare|over)\s+(?:the next\s+)?(\d+)\s+months?\b|"
                     r"\bfor the next\s+(\d+)\s+months?\b", re.I)
_AT_FIRST_MISS = re.compile(r"当时|那时|那一刻|首次(?:欠付|付不起)|\b(?:at that point|at the first missed payment)\b", re.I)


def requested_months(question):
    match = _MONTHS.search(question)
    months = int(next(x for x in match.groups() if x)) if match else 0
    return months if 1 <= months <= 360 else None


def payment_month(quote):
    """Convert a stated beginning/end of a numbered month to a ledger date."""
    dates = {int(m[1] or m[4]) - (str(m[2] or m[3]).lower() in ("初", "月初", "start", "beginning"))
             for m in _PAYMENT_MONTH.finditer(quote or "")}
    return next(iter(dates)) if len(dates) == 1 else None


def zero_return_confirmed(question):
    both = re.compile(r"(?:两|[三四]|这两)(?:个|种|条)?(?:方案|选项|路径)|各方案|"
                      r"\b(?:both|all)\s+(?:options|plans|paths)\b", re.I)
    return any(_ZERO_RETURN.search(s.group()) and both.search(s.group())
               and not _HYPOTHETICAL.search(s.group()) for s in _SENTENCES.finditer(question))


def has_opening_cash(inputs):
    savings = re.compile(r"存款|储蓄|现金|\b(?:cash|savings|liquid funds)\b", re.I)
    opening = re.compile(r"当前|起始|起初|现有|目前|手头|手里|手上|我有|一开始|\b(?:opening|initial|starting|have|currently)\b", re.I)
    return any(i.get("unit") == "money" and i.get("stated") and i.get("q") and savings.search(i["q"])
               and opening.search(i["q"]) for i in inputs)


def _option_id(match):
    token = (match[1] or match[2]).upper()
    return f"o{ord(token) - ord('A') + 1}" if token.isalpha() else f"o{token}"


def explicit_options(quote, options):
    mentions = {_option_id(m) for m in _OPTION.finditer(quote)}
    return [o["id"] for o in options if o["id"] in mentions or
            (len(o["label"]) >= 2 and re.search(
                re.escape(o["label"]) if re.search(r"[\u3400-\u9fff]", o["label"]) else rf"\b{re.escape(o['label'])}\b",
                quote, re.I))]


def scenario_scope(question, start, end, variants):
    """Scope a request to the condition established earlier in the same sentence."""
    sentence = next((s for s in _SENTENCES.finditer(question) if s.start() <= start < s.end()), None)
    if sentence is None:
        return {}
    context = question[sentence.start():end]
    keys = {v["key"] for v in variants if v.get("key") and any(
        term and len(term) >= 3 and term.casefold().strip("。！？!?") in context.casefold()
        for term in (v.get("q"), v.get("label")))}
    if len(keys) == 1:
        return {"variant_key": next(iter(keys))}
    if keys or (_HYPOTHETICAL.search(context) and re.search(
            r"改|提前|延后|再试算|\b(?:instead|earlier|later|change|what if)\b", context, re.I)):
        return {"scenario_missing": True}
    return {}


def extract_requests(question, raw, options, variants):
    """Bind explicit cash questions to an option and a scenario when identifiable."""
    option_ids = {o["id"] for o in options}
    variant_keys = {v["key"] for v in variants if v.get("key")}
    mentions = [(m.start(), m.end(), _option_id(m)) for m in _OPTION.finditer(question)]
    for o in options:
        label = o["label"]
        if len(label) >= 2:
            pattern = re.escape(label) if re.search(r"[\u3400-\u9fff]", label) else rf"\b{re.escape(label)}\b"
            mentions.extend((m.start(), m.end(), o["id"]) for m in re.finditer(pattern, question, re.I))
    mentions.sort()
    scenarios = []
    for v in variants:
        phrase = v.get("q") or v.get("label")
        match = re.search(re.escape(phrase), question, re.I) if phrase else None
        if match and v.get("key"):
            scenarios.append((match.start(), match.end(), v["key"]))

    candidates = []
    for span in _CLAUSES.finditer(question):
        quote = span.group().strip()
        for kind, pattern in _CASH_PATTERNS.items():
            if not pattern.search(quote):
                continue
            if kind == "cash_unpaid" and "差多少钱" in quote:
                sentence = next(s.group() for s in _SENTENCES.finditer(question)
                                if s.start() <= span.start() < s.end())
                if not re.search(r"现金|余额|付不起|无法支付|缺口|欠付", sentence) or re.search(r"相比|相差|比[^，。]{1,12}差", quote):
                    continue
            if kind in ("cash_zero_month", "cash_first_missed") and not _ASK_WHEN.search(quote):
                continue
            start = span.start() + len(span.group()) - len(span.group().lstrip())
            candidates.append((start, start + len(quote), kind, quote, {}))
            break
    for item in raw:
        if not isinstance(item, dict) or item.get("kind") not in CASH_KINDS:
            continue
        quote = item.get("q")
        start = question.find(quote) if isinstance(quote, str) and quote else -1
        if start < 0:
            continue
        end = start + len(quote)
        # Prefer the original quote and explicit scope when it agrees with the detected question.
        overlapping = [row for row in candidates if row[0] < end and start < row[1]]
        if overlapping and any(row[2] != item["kind"] for row in overlapping):
            continue
        candidates = [row for row in candidates if row not in overlapping]
        candidates.append((start, end, item["kind"], quote, item))

    found = []
    for start, end, kind, quote, item in sorted(candidates, key=lambda row: row[:3]):
        explicit = {oid for a, b, oid in mentions if start <= a < end and oid in option_ids}
        prior = [oid for a, b, oid in mentions if b <= start and oid in option_ids]
        if len(explicit) == 1:
            targets = sorted(explicit)
        elif len(explicit) > 1:
            targets = sorted(explicit)
        elif isinstance(item.get("option"), str) and item["option"] in option_ids:
            targets = [item["option"]]
        elif isinstance(item.get("options"), list) and prior and prior[-1] in item["options"]:
            targets = [prior[-1]]
        elif prior:
            targets = [prior[-1]]
        else:
            targets = sorted(option_ids)
        scope = {}
        if targets:
            scope["options"] = targets
        sentence = next((s for s in _SENTENCES.finditer(question) if s.start() <= start < s.end()), None)
        relevant = {key for a, b, key in scenarios if sentence and sentence.start() <= a < end}
        if len(relevant) == 1:
            scope["variant_key"] = next(iter(relevant))
        elif isinstance(item.get("variant_key"), str) and item["variant_key"] in variant_keys:
            scope["variant_key"] = item["variant_key"]
        elif sentence and _HYPOTHETICAL.search(question[sentence.start():end]):
            if len(variant_keys) == 1:
                scope["variant_key"] = next(iter(variant_keys))
            else:
                scope["scenario_missing"] = True
        month = _MONTH.search(quote)
        if month and kind == "cash_end":
            scope["month"] = int(month[1] or month[2])
        if kind == "cash_unpaid" and _AT_FIRST_MISS.search(quote):
            scope["at_first_miss"] = True
        found.append((start, end, kind, quote, scope))
    return found


def normalize_plan(raw, question, inputs, options, months, variants, currency):
    """Accept a closed cash schedule only when all entries use confirmed, quoted inputs."""
    if not isinstance(raw, dict) or not months or not options:
        return None
    complete, no_return = raw.get("complete_q"), raw.get("zero_return_q")
    if not all(isinstance(q, str) and q and q in question for q in (complete, no_return)):
        return None
    if not _CLOSED.search(complete) or not _ZERO_RETURN.search(no_return):
        return None
    for quote in (complete, no_return):
        containing = (s.group() for s in _SENTENCES.finditer(question) if quote in s.group())
        if _HYPOTHETICAL.search(quote) or any(_HYPOTHETICAL.search(sentence) for sentence in containing):
            return None
    if raw.get("months") not in (None, months):
        return None
    by_id = {i["id"]: i for i in inputs}
    opening_id = raw.get("opening_input")
    opening = by_id.get(opening_id) if isinstance(opening_id, str) else None
    if not opening or opening["unit"] != "money" or not opening.get("stated") or opening["value"] < 0:
        return None
    if opening.get("currency") not in (None, currency):
        return None
    variant_ids = {key for v in variants for key in v.get("change", {})}
    labels = {o["id"]: o["label"] for o in options}
    paths = raw.get("paths")
    if not isinstance(paths, dict) or paths.keys() != labels.keys():
        return None
    covered, cleaned = {opening_id}, {}
    for oid, rows in paths.items():
        if not isinstance(rows, list) or len(rows) > 14:
            return None
        out, used = [], set()
        for row in rows:
            if not isinstance(row, dict):
                return None
            pid, timing, direction, quote = (row.get(k) for k in ("input", "timing", "direction", "q"))
            if not isinstance(pid, str) or pid in used or pid == opening_id or pid not in by_id:
                return None
            if not isinstance(quote, str) or not quote or quote not in question:
                return None
            mentioned = {_option_id(m) for m in _OPTION.finditer(quote)}
            if mentioned and oid not in mentioned:
                return None
            inp = by_id[pid]
            if inp.get("q") and inp["q"] not in quote and quote not in inp["q"]:
                return None
            if inp.get("currency") not in (None, currency) or direction not in ("in", "out"):
                return None
            if timing == "monthly" and inp["unit"] in ("money_per_month", "money_per_year"):
                month = None
            elif timing == "spread" and inp["unit"] == "money" and _EVEN.search(quote):
                month = None
            elif timing == "once" and inp["unit"] == "money":
                month = row.get("month")
                if type(month) is not int or not 0 <= month <= months:
                    return None
            else:
                return None
            if not inp.get("stated") and not (pid in variant_ids and inp.get("value") is None):
                return None
            if inp.get("value") is not None and inp["value"] < 0:
                return None
            at_input = row.get("at_input")
            if at_input is not None:
                at = by_id.get(at_input) if isinstance(at_input, str) else None
                if (timing != "once" or not at or at["unit"] != "months" or not at.get("stated")
                        or at["value"] != month or payment_month(quote) != month):
                    return None
            used.add(pid)
            out.append({"input": pid, "timing": timing, "direction": direction, "q": quote,
                        **({"month": month} if month is not None else {}),
                        **({"at_input": at_input} if at_input else {})})
        covered.update(used)
        cleaned[oid] = out
    if any(i["id"] not in covered for i in inputs if i["unit"].startswith("money") and i.get("stated")):
        return None
    known_labels = raw.get("option_labels")
    if known_labels is not None and known_labels != labels:
        return None
    return {"opening_input": opening_id, "paths": cleaned, "option_labels": labels, "months": months,
            "complete_q": complete, "zero_return_q": no_return}


def render_schedule(plan, dimension):
    """Compile a validated schedule into the existing ledger toolkit."""
    lines = ["def path(life, option):", "    led = life.ledger()",
             f"    led.savings(life.p({plan['opening_input']!r}))"]
    for oid, rows in plan["paths"].items():
        if not rows:
            continue
        lines.append(f"    if option == {oid!r}:")
        for row in rows:
            amount = f"life.p({row['input']!r})"
            if row["direction"] == "out":
                amount = "-" + amount
            if row["timing"] == "once":
                at = f"life.p({row['at_input']!r})" if row.get("at_input") else row["month"]
                lines.append(f"        led.cash({amount}, at={at})")
            else:
                if row["timing"] == "spread":
                    amount += " / life.months"
                lines.append(f"        led.monthly({amount})")
    lines.append(f"    return {{{dimension!r}: led}}")
    return "\n".join(lines)
