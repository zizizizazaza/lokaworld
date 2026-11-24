"""
profile.py — turn a personal-decision question into a structured profile.

The user picks "个人决策" in the UI, so this module never classifies whether a
question is personal — it only reads the person's numbers out of the text.
Rule: copy what the user said, never invent. A field the text does not give
comes back null and is listed in `missing`; the assumptions step fills it later
with a value that is clearly labelled as assumed.

Output shape (also what the frontend profile card edits):
    {
      "lang": "zh" | "en",
      "summary": one line restating the decision,
      "profile": {age, prior_failures, prior_successes, savings, monthly_burn,
                  offer_salary, attempt_months, horizon_years, currency},
      "provided": [fields the user actually stated],
      "missing":  [required fields still null],
      "options":  [{"key": "try", "label": ...}, {"key": "job", "label": ...}],
      "variants": [{"key", "label", "profile": {field: new value}}]
    }
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable, Dict, List, Optional

CompleteFn = Callable[[str, str], str]

PROFILE_FIELDS = ("age", "prior_failures", "prior_successes", "savings",
                  "monthly_burn", "offer_salary", "attempt_months",
                  "horizon_years")
# Without these the engine has nothing to stand on. monthly_burn is required
# but may be estimated by the assumptions step (flagged as assumed).
REQUIRED = ("prior_failures", "savings", "monthly_burn", "offer_salary",
            "attempt_months")
DEFAULT_HORIZON_YEARS = 10

_CJK = re.compile(r"[一-鿿]")
_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


def detect_lang(text: str) -> str:
    return "zh" if _CJK.search(text or "") else "en"


_SYS = (
    "You extract a structured profile from a PERSONAL DECISION question: one "
    "person choosing between continuing a risky venture (another startup "
    "attempt, a new business, a career gamble) and a safe option (a job offer). "
    "Copy numbers the text states; NEVER invent a number the text does not give "
    "— use null. Convert units: '4 万美元' = 40000, '15 万年薪' = 150000 per year, "
    "'18 个月' = 18, '$40k' = 40000. Money stays in the currency stated "
    "(default USD).\n"
    "Return ONLY this JSON object:\n"
    "{\n"
    '  "summary": "one sentence restating the decision, in the question\'s language",\n'
    '  "age": int|null,\n'
    '  "prior_failures": int|null   // past attempts that did NOT work,\n'
    '  "prior_successes": int|null  // past attempts that worked even a little; 0 if the text says all failed,\n'
    '  "savings": number|null,\n'
    '  "monthly_burn": number|null  // personal living cost per month while trying,\n'
    '  "offer_salary": number|null  // annual salary of the safe option,\n'
    '  "attempt_months": int|null   // how long the next attempt would run,\n'
    '  "horizon_years": int|null    // only if the text names an evaluation window,\n'
    '  "currency": "USD"|"CNY"|...,\n'
    '  "option_try": "short label of the risky option, question\'s language",\n'
    '  "option_safe": "short label of the safe option, question\'s language",\n'
    '  "variants": [ {"label": "what-if the text asks for, question\'s language",\n'
    '                 "change": {"<field>": <new value>}} ]   // only what-ifs the text asks for;\n'
    '                 // "had one small success before" → {"prior_successes": 1};\n'
    '                 // "twice the savings" → {"savings": <2x>}\n'
    "}\n"
    "No prose."
)


def _parse(raw: str) -> Optional[Dict[str, Any]]:
    m = _JSON_RE.search(raw or "")
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        # tolerate // comments the model may echo from the template
        try:
            cleaned = re.sub(r"//[^\n]*", "", m.group(0))
            obj = json.loads(cleaned)
            return obj if isinstance(obj, dict) else None
        except json.JSONDecodeError:
            return None


def _num(v: Any) -> Optional[float]:
    if v is None or isinstance(v, bool):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x and abs(x) != float("inf") else None


def default_variants(profile: Dict[str, Any], lang: str) -> List[Dict[str, Any]]:
    """The two what-ifs the decision report always shows unless the user gave
    their own: one past small success, and double the savings."""
    out = []
    if not (profile.get("prior_successes") or 0):
        out.append({"key": "small_success",
                    "label": "前面有过一次小成功" if lang == "zh" else "Had one small success before",
                    "profile": {"prior_successes": 1}})
    sav = _num(profile.get("savings"))
    if sav:
        out.append({"key": "double_savings",
                    "label": "存款多一倍" if lang == "zh" else "Twice the savings",
                    "profile": {"savings": sav * 2}})
    return out


def normalize(obj: Dict[str, Any], question: str) -> Dict[str, Any]:
    """Coerce an extracted (or user-edited) profile into the canonical shape."""
    lang = obj.get("lang") or detect_lang(question)
    src = obj.get("profile") if isinstance(obj.get("profile"), dict) else obj
    prof: Dict[str, Any] = {}
    provided = []
    for f in PROFILE_FIELDS:
        x = _num(src.get(f))
        if x is not None and x >= 0:
            prof[f] = int(round(x)) if f in ("age", "prior_failures", "prior_successes",
                                             "attempt_months", "horizon_years") else x
            provided.append(f)
        else:
            prof[f] = None
    # An explicit provided list (frontend edits) wins over "non-null".
    if isinstance(obj.get("provided"), list):
        provided = [f for f in obj["provided"] if f in PROFILE_FIELDS and prof.get(f) is not None]
    if prof["prior_successes"] is None and prof["prior_failures"] is not None:
        prof["prior_successes"] = 0
    if prof["horizon_years"] is None:
        prof["horizon_years"] = DEFAULT_HORIZON_YEARS
    cur = str(src.get("currency") or obj.get("currency") or "USD").strip().upper()[:8]
    prof["currency"] = cur or "USD"

    def _in_lang(text: Any, fallback: str) -> str:
        """Model labels sometimes come back in the other language; a Chinese
        title on an English report (or the reverse) reads as a bug."""
        s = str(text or "").strip()
        if not s or (lang == "en") == bool(_CJK.search(s)):
            return fallback
        return s[:60]

    opts = obj.get("options")
    if not (isinstance(opts, list) and len(opts) >= 2):
        opts = [
            {"key": "try", "label": _in_lang(obj.get("option_try"),
                                             "继续再做一次" if lang == "zh" else "Try once more")},
            {"key": "job", "label": _in_lang(obj.get("option_safe"),
                                             "接下这份工作" if lang == "zh" else "Take the job")},
        ]
    summary = obj.get("summary")
    if lang == "en" and _CJK.search(str(summary or "")):
        summary = None

    variants = []
    raw_vars = obj.get("variants")
    if isinstance(raw_vars, list):
        for i, v in enumerate(raw_vars):
            if not isinstance(v, dict):
                continue
            change = v.get("profile") if isinstance(v.get("profile"), dict) else v.get("change")
            if not isinstance(change, dict):
                continue
            clean = {k: _num(val) for k, val in change.items()
                     if k in PROFILE_FIELDS and _num(val) is not None}
            if clean:
                variants.append({"key": str(v.get("key") or f"v{i + 1}")[:24],
                                 "label": _in_lang(v.get("label"),
                                                   f"对比 {i + 1}" if lang == "zh" else f"Variant {i + 1}"),
                                 "profile": clean})
    if not variants:
        variants = default_variants(prof, lang)

    return {
        "lang": lang,
        "summary": str(summary or question or "")[:300],
        "profile": prof,
        "provided": provided,
        "missing": [f for f in REQUIRED if prof.get(f) is None],
        "options": opts[:2],
        "variants": variants[:4],
    }


def extract_profile(question: str, complete_fn: Optional[CompleteFn] = None) -> Dict[str, Any]:
    """LLM read of the question → normalized profile. Never raises: on any
    failure it returns an empty profile with everything listed as missing."""
    if complete_fn is None:
        try:
            from ..llm_adapter import complete as complete_fn  # type: ignore
        except ImportError:
            complete_fn = None
    obj = None
    if complete_fn is not None:
        try:
            language = "Simplified Chinese" if detect_lang(question) == "zh" else "English"
            obj = _parse(complete_fn(
                _SYS, f"Question:\n{question}\n\nWrite summary, option labels and variant "
                      f"labels in {language}.\nOutput the JSON object."))
        except Exception:  # noqa: BLE001
            obj = None
    return normalize(obj or {}, question)
