#!/usr/bin/env python3
"""Compile the US attitude layer from the General Social Survey.

    python scripts/build_gss_layer.py --dta /path/to/gss7224_r3a.dta

Why a SEPARATE pool rather than attitude columns bolted onto the PUMS pool:
GSS and PUMS interview different people. Joining them on shared demographics
would be statistical matching — a synthesis — and every attitude in the result
would belong to somebody else. A GSS respondent answered the demographic AND
the attitude questions herself, so a pool built from GSS rows keeps the whole
record real, which is the property the PUMS pool has and the one the product
claims. The two pools are alternatives, picked per topic:

    income/employment/geography questions  -> us   (1M records, no attitudes)
    support, trust, partisanship questions -> us_gss (fewer records, attitudes)

Download (no registration; terms require the citation recorded in MANIFEST):
    https://gss.norc.org/content/dam/gss/get-the-data/documents/stata/GSS_stata.zip

Dimension names deliberately match the PUMS layer wherever the concept is the
same (age, sex, region, education, ethnicity, marital_status, employment,
income). Node-name constraints, the coarse reporting groups and the report's
group table all key off those names, so a rename here would silently switch
those features off for this pool.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "backend" / "data" / "population"
OUT = PACK / "us_gss"

_ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
_NULL = "-"

# GSS runs on a rotating questionnaire: only a subset of respondents is asked
# any given attitude block. Everything here is carried, but a dimension whose
# coverage is poor must be visible as such rather than quietly thinning the
# denominator — build_gss_layer reports per-dimension coverage and the audit
# records it.
CORE_ATTITUDES = ["party_id", "political_view", "happiness",
                  "financial_satisfaction", "religion"]
ROTATING_ATTITUDES = ["social_trust", "confidence_government",
                      "confidence_business", "confidence_press",
                      "redistribution_view"]

SOURCE_COLS = [
    "year", "age", "sex", "degree", "race", "hispanic", "region", "realinc",
    "marital", "wrkstat", "partyid", "polviews", "trust", "confed", "conbus",
    "conpress", "happy", "satfin", "relig", "eqwlth", "wtssps",
]

DIMS = [
    "age", "sex", "region", "education", "income", "employment",
    "ethnicity", "marital_status",
    "party_id", "political_view", "happiness", "financial_satisfaction",
    "religion",
    "social_trust", "confidence_government", "confidence_business",
    "confidence_press", "redistribution_view",
]


def _s(v: Any) -> Optional[str]:
    """Stata categorical -> str, with GSS's non-answers treated as missing.

    'no answer' / 'don't know' / 'iap' (inapplicable — the rotation marker) are
    absences of data, not categories. Keeping them would turn "we did not ask"
    into an opinion.
    """
    if v is None:
        return None
    try:
        if isinstance(v, float) and math.isnan(v):
            return None
    except (TypeError, ValueError):
        pass
    s = str(v).strip()
    if not s or s.lower() in {
            "nan", "iap", "no answer", "don't know", "dont know", "dk",
            "not applicable", "skipped on web", "see codebook",
            "uncodeable", "refused"}:
        return None
    return s


AGE_BANDS = [(18, 24, "18-24"), (25, 34, "25-34"), (35, 44, "35-44"),
             (45, 54, "45-54"), (55, 64, "55-64"), (65, 74, "65-74"),
             (75, 84, "75-84"), (85, 200, "85+")]

# Same cut points as the PUMS layer, so the two pools report in one vocabulary.
INCOME_BANDS = [(-1e9, 0, "No income / loss"), (1, 15000, "<$15k"),
                (15000, 35000, "$15k-35k"), (35000, 50000, "$35k-50k"),
                (50000, 75000, "$50k-75k"), (75000, 100000, "$75k-100k"),
                (100000, 150000, "$100k-150k"), (150000, 1e12, "$150k+")]

DEGREE = {"less than high school": "Less than high school",
          "lt high school": "Less than high school",
          "high school": "High school",
          "associate/junior college": "Associate",
          "junior college": "Associate",
          "bachelor's": "Bachelor", "bachelor": "Bachelor",
          "graduate": "Graduate"}

# Matched on a prefix, not equality: GSS spells these out in full ("working
# full time", "with a job, but not at work because of temporary illness…"),
# and the 2018+ waves differ in wording from the older ones.
WRKSTAT_PREFIX = [
    ("working full", "Employed"), ("working part", "Employed"),
    ("with a job", "Employed"), ("temp not working", "Employed"),
    ("unemployed", "Unemployed"), ("unempl", "Unemployed"),
    ("retired", "Not in labor force"), ("in school", "Not in labor force"),
    ("school", "Not in labor force"), ("keeping house", "Not in labor force"),
    ("other", "Not in labor force"),
]

# 2018+ waves already report the four census regions; the nine-division labels
# are kept for older waves in case --since is moved back.
REGION = {
    "northeast": "Northeast", "midwest": "Midwest",
    "south": "South", "west": "West",
    "new england": "Northeast", "middle atlantic": "Northeast",
    "e. nor. central": "Midwest", "w. nor. central": "Midwest",
    "south atlantic": "South", "e. sou. central": "South",
    "w. sou. central": "South",
    "mountain": "West", "pacific": "West",
}

MARITAL = {"married": "Married", "widowed": "Widowed", "divorced": "Divorced",
           "separated": "Separated", "never married": "Never married"}

PARTY = {
    "strong democrat": "Democrat", "not very strong democrat": "Democrat",
    "independent, close to democrat": "Lean Democrat",
    "independent (neither, no response)": "Independent",
    "independent, close to republican": "Lean Republican",
    "not very strong republican": "Republican",
    "strong republican": "Republican", "other party": "Other",
}

POLVIEWS = {
    "extremely liberal": "Liberal", "liberal": "Liberal",
    "slightly liberal": "Slightly liberal",
    "moderate, middle of the road": "Moderate",
    "slightly conservative": "Slightly conservative",
    "conservative": "Conservative", "extremely conservative": "Conservative",
}

TRUST = {"most people can be trusted": "Trusting",
         "can't be too careful": "Cautious", "depends": "Depends"}

CONF = {"a great deal": "High", "only some": "Some", "hardly any": "Low"}

HAPPY = {"very happy": "Very happy", "pretty happy": "Pretty happy",
         "not too happy": "Not too happy"}

SATFIN = {"pretty well satisfied": "Satisfied",
          "more or less satisfied": "More or less",
          "not satisfied at all": "Not satisfied"}

RELIG = {"protestant": "Protestant", "catholic": "Catholic", "jewish": "Jewish",
         "none": "None", "other": "Other", "buddhism": "Other",
         "hinduism": "Other", "other eastern religions": "Other",
         "moslem/islam": "Muslim", "muslim/islam": "Muslim",
         "orthodox-christian": "Orthodox", "christian": "Protestant",
         "native american": "Other", "inter-nondenominational": "Protestant"}

# A 1-7 scale whose endpoints GSS labels in words and whose middle points come
# through as bare numbers ('4.0'). Folded to five buckets so each has usable
# sample size once the rotation is accounted for.
EQWLTH = {"the government should reduce income differences": "Govt should reduce",
          "2.0": "Govt should reduce", "3.0": "Lean reduce",
          "4.0": "Middle", "5.0": "Lean no action",
          "6.0": "No govt action",
          "the government should not concern itself with reducing income "
          "differences": "No govt action"}


def _band(value: Optional[float], bands) -> Optional[str]:
    if value is None:
        return None
    for lo, hi, label in bands:
        if lo <= value <= hi:
            return label
    return None


def _map(raw: Optional[str], table: Dict[str, str]) -> Optional[str]:
    if raw is None:
        return None
    return table.get(raw.strip().lower())


def _prefix(raw: Optional[str], table: List[tuple]) -> Optional[str]:
    """First prefix that matches. Order matters — 'unemployed' must be tested
    before 'other', and 'working full' before any shorter stem."""
    if raw is None:
        return None
    s = raw.strip().lower()
    for stem, value in table:
        if s.startswith(stem):
            return value
    return None


def _ethnicity(race: Optional[str], hisp: Optional[str]) -> Optional[str]:
    """Hispanic origin takes precedence over race, as in the PUMS layer."""
    if hisp and hisp.strip().lower() not in {"not hispanic", "none"}:
        return "Hispanic"
    return {"white": "White (non-Hispanic)", "black": "Black (non-Hispanic)",
            "other": "Other race"}.get((race or "").strip().lower())


def build_rows(dta: Path, since: int) -> List[Dict[str, Any]]:
    import pandas as pd
    print(f"  reading {dta.name} …", flush=True)
    df = pd.read_stata(dta, columns=SOURCE_COLS, convert_categoricals=True)
    print(f"  {len(df):,} respondents, {df.year.min():.0f}-{df.year.max():.0f}",
          flush=True)
    df = df[df.year >= since]
    print(f"  {len(df):,} from {since} onward", flush=True)

    rows: List[Dict[str, Any]] = []
    for r in df.itertuples(index=False):
        try:
            w = float(r.wtssps)
        except (TypeError, ValueError):
            w = float("nan")
        if not (w > 0):
            continue
        try:
            age = float(r.age)
        except (TypeError, ValueError):
            age = None
        if age is None or math.isnan(age) or age < 18:
            continue
        try:
            inc = float(r.realinc)
            inc = None if math.isnan(inc) else inc
        except (TypeError, ValueError):
            inc = None
        rows.append({
            "w": w,
            "age": _band(age, AGE_BANDS),
            "sex": (_s(r.sex) or "").capitalize() or None,
            "region": _map(_s(r.region), REGION),
            "education": _map(_s(r.degree), DEGREE),
            "income": _band(inc, INCOME_BANDS),
            "employment": _prefix(_s(r.wrkstat), WRKSTAT_PREFIX),
            "ethnicity": _ethnicity(_s(r.race), _s(r.hispanic)),
            "marital_status": _map(_s(r.marital), MARITAL),
            "party_id": _map(_s(r.partyid), PARTY),
            "political_view": _map(_s(r.polviews), POLVIEWS),
            "happiness": _map(_s(r.happy), HAPPY),
            "financial_satisfaction": _map(_s(r.satfin), SATFIN),
            "religion": _map(_s(r.relig), RELIG),
            "social_trust": _map(_s(r.trust), TRUST),
            "confidence_government": _map(_s(r.confed), CONF),
            "confidence_business": _map(_s(r.conbus), CONF),
            "confidence_press": _map(_s(r.conpress), CONF),
            "redistribution_view": _map(_s(r.eqwlth), EQWLTH),
        })
    return rows


def draw(rows: List[Dict[str, Any]], k: int, seed: int) -> List[Dict[str, Any]]:
    """Weight-proportional draw WITH replacement.

    GSS has far fewer respondents than PUMS, so a without-replacement scheme
    would be capped by the respondent count and would also distort weights at
    the tails. Drawing with replacement keeps the pool self-weighting at any
    requested size; the cost is repeated source records, which is honest for a
    survey of this size and is recorded in the audit as `unique_respondents`.
    """
    rng = random.Random(seed)
    cum, total = [], 0.0
    for r in rows:
        total += r["w"]
        cum.append(total)
    import bisect
    out = []
    for _ in range(k):
        x = rng.random() * total
        out.append(rows[min(bisect.bisect_right(cum, x), len(rows) - 1)])
    return out


def _coarse_maps() -> Dict[str, Any]:
    """Reuse the runtime's coarse groupings, exactly as the PUMS builder does.

    A packed pool must ship its coarse groups already derived: the loader
    refuses to rewrite a multi-MB code string at start-up, so a pool built
    without them simply has no reporting groups and the report table comes out
    almost empty — which is what happened on this layer's first build.

    Loaded straight from the file: importing it as `app.services...` would run
    the backend package's __init__ and pull in the LLM client.
    """
    import importlib.util
    path = ROOT / "backend" / "app" / "services" / "population_pack.py"
    spec = importlib.util.spec_from_file_location("_pack_maps", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)          # type: ignore[union-attr]
    return mod._COARSE_MAPS


def assemble(drawn: List[Dict[str, Any]], rows: List[Dict[str, Any]],
             source_id: str) -> Dict[str, Any]:
    total_w = sum(r["w"] for r in rows) or 1.0

    # Derive the coarse reporting groups into every record before packing.
    dims = list(DIMS)
    for src, (new_dim, mapping) in _coarse_maps().items():
        if src not in dims or new_dim in dims:
            continue
        dims.append(new_dim)
        for bucket in (rows, drawn):
            for r in bucket:
                raw = r.get(src)
                r[new_dim] = mapping.get(raw, "Other") if raw is not None else None

    marginals: Dict[str, Dict[str, float]] = {}
    for d in dims:
        acc: Dict[str, float] = {}
        known = 0.0
        for r in rows:
            v = r.get(d)
            if v is not None:
                acc[v] = acc.get(v, 0.0) + r["w"]
                known += r["w"]
        if known > 0:
            marginals[d] = {k: round(v / known, 6)
                            for k, v in sorted(acc.items(), key=lambda x: -x[1])}

    codes: List[List[str]] = []
    index: List[Dict[str, int]] = []
    for d in dims:
        seen: Dict[str, int] = {}
        vals: List[str] = []
        for r in drawn:
            v = r.get(d)
            if v is not None and v not in seen:
                seen[v] = len(vals)
                vals.append(v)
        codes.append(vals)
        index.append(seen)
    packed = "".join(
        (_ALPHABET[index[c][r[dims[c]]]] if r.get(dims[c]) is not None else _NULL)
        for r in drawn for c in range(len(dims)))

    coverage = {d: round(sum(1 for r in drawn if r.get(d) is not None) / max(len(drawn), 1), 4)
                for d in dims}
    return {
        "pool": {"source_id": source_id, "format": "packed_v1", "tier": "deep",
                 "dims": dims, "codes": codes, "n": len(drawn), "packed": packed},
        "marginals": marginals,
        "coverage": coverage,
        "population_represented": round(total_w),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dta", required=True, help="path to gss7224_r3a.dta")
    ap.add_argument("--size", type=int, default=200000)
    ap.add_argument("--since", type=int, default=2018,
                    help="GSS spans 1972-2024; mixing eras would blur what a "
                         "political label means (default: 2018)")
    ap.add_argument("--seed", type=int, default=20260814)
    args = ap.parse_args()

    dta = Path(args.dta)
    if not dta.exists():
        raise SystemExit(f"not found: {dta}")
    OUT.mkdir(parents=True, exist_ok=True)

    print(f"GSS → US attitude layer  ({dta.name})", flush=True)
    rows = build_rows(dta, args.since)
    if not rows:
        raise SystemExit("no usable respondents")
    print(f"  {len(rows):,} usable respondents (18+, positive weight)", flush=True)

    source_id = f"us_gss_{args.since}_2024"
    built = assemble(draw(rows, args.size, args.seed), rows, source_id)
    pool = built["pool"]

    (OUT / "sample.json").write_text(
        json.dumps(pool, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8")
    size_mb = (OUT / "sample.json").stat().st_size / 1048576
    print(f"  wrote us_gss/sample.json ({size_mb:.1f} MB, "
          f"{pool['n']:,} records, {len(DIMS)} dims)", flush=True)

    print("  coverage by dimension:")
    for d in pool["dims"]:
        c = built["coverage"][d]
        flag = "" if c >= 0.95 else ("  <- rotating block" if c < 0.75 else "  <- partial")
        print(f"    {d:26s} {c:6.1%}{flag}")

    (OUT / "audit.json").write_text(json.dumps({
        "source_id": source_id,
        "stats": {"unique_respondents": len(rows), "pool_size": pool["n"],
                  "population_represented": built["population_represented"],
                  "years": f"{args.since}-2024"},
        "coverage": built["coverage"],
        "marginals": built["marginals"],
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    mpath = PACK / "MANIFEST.json"
    manifest = json.loads(mpath.read_text(encoding="utf-8")) if mpath.exists() else {"sources": []}
    manifest["sources"] = [s for s in manifest.get("sources", [])
                           if s.get("id") != source_id]
    manifest["sources"].append({
        "id": source_id,
        "url": "https://gss.norc.org/content/dam/gss/get-the-data/documents/"
               "stata/GSS_stata.zip",
        "downloaded_at": date.today().isoformat(),
        "license": "NORC at the University of Chicago — public data, no "
                   "registration or commercial restriction; citation required",
        "citation": "The General Social Survey (GSS) is a project of the "
                    "independent research organization NORC at the University "
                    "of Chicago, with principal funding from the National "
                    "Science Foundation.",
        "reference_year": 2024,
        "scope": f"US persons aged 18+, GSS {args.since}-2024 waves",
        "unique_respondents": len(rows),
        "pool_size": pool["n"],
        "population_represented": built["population_represented"],
        "sampling": f"weight-proportional draw with replacement on wtssps, "
                    f"seed={args.seed}; pool is self-weighting",
        "dimensions": pool["dims"],
        "coverage": built["coverage"],
        "artifact": "us_gss/sample.json",
        "audit": "us_gss/audit.json",
        "role": "US attitude layer. Same respondent answered the demographic "
                "AND attitude questions, so records stay whole — no statistical "
                "matching. Fewer records than the PUMS layer and no sub-region "
                "geography; use it when the question is about opinion.",
    })
    manifest["generated_at"] = date.today().isoformat()
    mpath.write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                     encoding="utf-8")
    print(f"  MANIFEST updated ({len(manifest['sources'])} sources)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
