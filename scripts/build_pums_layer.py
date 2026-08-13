#!/usr/bin/env python3
"""Compile the US deep layer of the population pack from ACS PUMS.

Input is the person-records zip downloaded manually from census.gov
(www2.census.gov sits behind a Cloudflare challenge, so this step is not
automated):

    https://www2.census.gov/programs-surveys/acs/data/pums/2023/1-Year/csv_pus.zip

    python scripts/build_pums_layer.py --zip E:/ChromeDownload/csv_pus.zip

Why a record pool and not marginals: each PUMS row is one real surveyed
person, so drawing whole rows preserves the joint distribution
(age x income x education) that per-dimension marginal draws destroy. Rows are
drawn with probability proportional to PWGTP (the Census sampling weight), so
the resulting pool is self-weighting for simple aggregates.

Two streaming passes, O(1) memory: measure the population, then draw a
systematic PPS sample of the requested size. The 2.3 GB of CSV is never held
in RAM, and the output is a packed code string rather than JSON objects — a
million people cost ~13 MB on disk and in memory instead of ~120 MB and ~930.

Outputs (committed):
    backend/data/population/us/sample.json  — the record pool the sim samples
    backend/data/population/us/audit.json   — sample vs full-file marginals
and appends this source to backend/data/population/MANIFEST.json.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import random
import sys
import zipfile
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "backend" / "data" / "population"
US = PACK / "us"

# --- ACS PUMS code maps -----------------------------------------------------
# Stable public classifications (ACS PUMS data dictionary). Values we cannot
# map are left as None: missing stays missing, never imputed.

SEX = {"1": "Male", "2": "Female"}
REGION = {"1": "Northeast", "2": "Midwest", "3": "South", "4": "West",
          "9": "Puerto Rico"}
ESR = {"1": "Employed", "2": "Employed", "3": "Unemployed",
       "4": "Armed forces", "5": "Armed forces", "6": "Not in labor force"}
MAR = {"1": "Married", "2": "Widowed", "3": "Divorced", "4": "Separated",
       "5": "Never married"}
HICOV = {"1": "Insured", "2": "Uninsured"}


def edu(code: str) -> Optional[str]:
    """SCHL (24 levels) collapsed to 6 — enough to drive behaviour, few enough
    that every bucket still has usable sample size."""
    try:
        c = int(code)
    except (TypeError, ValueError):
        return None
    if c <= 15:
        return "Less than high school"
    if c <= 17:
        return "High school"
    if c <= 19:
        return "Some college"
    if c == 20:
        return "Associate"
    if c == 21:
        return "Bachelor"
    if c <= 24:
        return "Graduate"
    return None


def ethnicity(rac1p: str, hisp: str) -> Optional[str]:
    """Standard Census practice: Hispanic origin takes precedence over race."""
    if hisp and hisp not in ("01", "1"):
        return "Hispanic"
    return {"1": "White (non-Hispanic)", "2": "Black (non-Hispanic)",
            "3": "American Indian / Alaska Native",
            "4": "American Indian / Alaska Native",
            "5": "American Indian / Alaska Native",
            "6": "Asian (non-Hispanic)", "7": "Pacific Islander",
            "8": "Other race", "9": "Two or more races"}.get(rac1p)


AGE_BANDS = [(0, 17, "Under 18"), (18, 24, "18-24"), (25, 34, "25-34"),
             (35, 44, "35-44"), (45, 54, "45-54"), (55, 64, "55-64"),
             (65, 74, "65-74"), (75, 84, "75-84"), (85, 200, "85+")]


def age_band(age: int) -> Optional[str]:
    for lo, hi, label in AGE_BANDS:
        if lo <= age <= hi:
            return label
    return None


INCOME_BANDS = [(-10**9, 0, "No income / loss"), (1, 15000, "<$15k"),
                (15000, 35000, "$15k-35k"), (35000, 50000, "$35k-50k"),
                (50000, 75000, "$50k-75k"), (75000, 100000, "$75k-100k"),
                (100000, 150000, "$100k-150k"), (150000, 10**12, "$150k+")]


def income_band(pincp: str, adjinc: str) -> Optional[str]:
    """PINCP adjusted to constant dollars via ADJINC (a 6-decimal integer).
    Blank for people under 15 — those stay None rather than becoming '$0'."""
    if pincp is None or pincp == "":
        return None
    try:
        val = float(pincp)
        if adjinc:
            val *= float(adjinc) / 1_000_000.0
    except (TypeError, ValueError):
        return None
    for lo, hi, label in INCOME_BANDS:
        if lo <= val <= hi:
            return label
    return None


# Order matters: it is the `dims` contract consumed by _build_sampler().
DIMS = ["age", "sex", "region", "education", "income", "employment",
        "ethnicity", "marital_status", "health_insurance"]

# Packed encoding — one character per dimension per person.
#
# The obvious JSON ({"v": ["25-34", "Female", ...]}) costs ~124 bytes on disk
# and ~970 bytes in RAM per record, because every cell repeats its value as a
# Python string. At a million records that is 118 MB on disk (over GitHub's
# 100 MB file limit) and ~930 MB resident. Every dimension here has at most a
# few dozen values, so storing a code per cell and one shared codebook costs
# 1 byte per cell instead: ~14 MB for a million people, held as a single str.
_ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
NULL_CHAR = "-"


def _encode_cell(idx: Optional[int]) -> str:
    if idx is None:
        return NULL_CHAR
    if idx >= len(_ALPHABET):
        raise ValueError(f"dimension has more than {len(_ALPHABET)} values; "
                         "widen the packed encoding before adding it")
    return _ALPHABET[idx]


def _coarse_maps() -> Dict[str, Any]:
    """Reuse the runtime's coarse groupings so the pack ships them already
    derived — the loader then never has to rewrite a multi-MB code string.

    Loaded straight from the file: importing it as `app.services...` would run
    the backend package's __init__, which pulls in the LLM client and its
    dependencies that this offline build script has no reason to need.
    """
    import importlib.util
    path = ROOT / "backend" / "app" / "services" / "population_pack.py"
    spec = importlib.util.spec_from_file_location("_pack_maps", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)          # type: ignore[union-attr]
    return mod._COARSE_MAPS


def _stream_records(zf: zipfile.ZipFile, members: List[str], min_age: int):
    """Yield (encoded row, PWGTP) for every eligible person, streaming."""
    for member in members:
        with zf.open(member) as raw:
            stream = io.TextIOWrapper(raw, encoding="utf-8", errors="replace",
                                      newline="")
            reader = csv.reader(stream)
            header = next(reader)
            ix = {c: i for i, c in enumerate(header)}
            need = ["AGEP", "SEX", "REGION", "SCHL", "PINCP", "ADJINC", "ESR",
                    "RAC1P", "HISP", "MAR", "HICOV", "PWGTP"]
            missing = [c for c in need if c not in ix]
            if missing:
                raise SystemExit(f"{member}: missing columns {missing}")
            for row in reader:
                try:
                    age = int(row[ix["AGEP"]])
                    w = float(row[ix["PWGTP"]] or 0)
                except (TypeError, ValueError, IndexError):
                    yield None, 0.0
                    continue
                if w <= 0 or age < min_age:
                    yield None, w
                    continue
                yield [
                    age_band(age),
                    SEX.get(row[ix["SEX"]]),
                    REGION.get(row[ix["REGION"]]),
                    edu(row[ix["SCHL"]]),
                    income_band(row[ix["PINCP"]], row[ix["ADJINC"]]),
                    ESR.get(row[ix["ESR"]]),
                    ethnicity(row[ix["RAC1P"]], row[ix["HISP"]]),
                    MAR.get(row[ix["MAR"]]),
                    HICOV.get(row[ix["HICOV"]]),
                ], w


def compile_pums(zip_path: Path, k: int, min_age: int, seed: int) -> Dict[str, Any]:
    """Two passes: measure the population, then draw a PPS sample of size k.

    Systematic probability-proportional-to-size sampling WITH replacement,
    rather than a weighted reservoir. A reservoir draws each source record at
    most once, so once k approaches a sizeable fraction of the file the sample
    saturates and drifts back toward the UNWEIGHTED distribution — at k=1M out
    of 2.76M records that pushed the age error from 0.005 to 0.025. Sampling
    with replacement stays exactly weight-proportional at any k, and duplicates
    are harmless here because only 14 coarse attributes are retained: two
    "identical" rows were never distinguishable in the first place.
    """
    rng = random.Random(seed)
    read = kept = skipped_weight = 0
    # Weighted marginals over the FULL file (not just the sample) — the
    # reference the sample is audited against.
    totals: Dict[str, Dict[str, float]] = defaultdict(lambda: defaultdict(float))
    total_weight = 0.0

    zf = zipfile.ZipFile(zip_path)
    members = [n for n in zf.namelist() if n.lower().endswith(".csv")]
    print(f"  members: {members}", flush=True)

    print("  pass 1/2 — measuring the population", flush=True)
    for rec, w in _stream_records(zf, members, min_age):
        read += 1
        if read % 500_000 == 0:
            print(f"    …{read:,} rows read, {kept:,} eligible", flush=True)
        if rec is None:
            if w <= 0:
                skipped_weight += 1
            continue
        kept += 1
        total_weight += w
        for dim, val in zip(DIMS, rec):
            if val is not None:
                totals[dim][val] += w
    if total_weight <= 0 or kept == 0:
        raise SystemExit("no eligible records found")

    print(f"  pass 2/2 — drawing {k:,} PPS samples from "
          f"{kept:,} records ({round(total_weight):,} people)", flush=True)
    drawn: List[List[Any]] = []
    step = total_weight / float(k)
    target = rng.random() * step        # random start keeps the draw unbiased
    cum = 0.0
    for rec, w in _stream_records(zf, members, min_age):
        if rec is None:
            continue
        cum += w
        while cum >= target and len(drawn) < k:
            drawn.append(list(rec))
            target += step
    while len(drawn) < k:               # rounding tail
        drawn.append(list(drawn[-1]))

    return _assemble(drawn, totals, total_weight, read, kept, skipped_weight)


def _assemble(drawn: List[List[Any]], totals: Dict[str, Dict[str, float]],
              total_weight: float, read: int, kept: int,
              skipped_weight: int) -> Dict[str, Any]:
    """Codebook + packed string + the audit reference marginals."""
    print(f"  read {read:,} rows → {kept:,} eligible; "
          f"{skipped_weight:,} zero-weight rows dropped", flush=True)
    # The draw was weight-proportional, so the pool is self-weighting: every
    # retained record carries equal weight and no weight column is stored.
    marginals = {d: {k2: round(v / total_weight, 6)
                     for k2, v in sorted(vals.items(), key=lambda x: -x[1])}
                 for d, vals in totals.items()}

    # Append the coarse reporting groups now, so the loader ships them without
    # rewriting the packed string at start-up.
    coarse = _coarse_maps()
    dims = list(DIMS)
    derived: List[tuple] = []
    for src, (new_dim, mapping) in coarse.items():
        if src in dims and new_dim not in dims:
            derived.append((dims.index(src), new_dim, mapping))
            dims.append(new_dim)
            # Fold the source dimension's full-file marginals into the coarse
            # groups too, so the audit has a reference to compare against.
            # Without it every derived dimension scored a meaningless TVD of
            # 0.5 — measured against an empty target.
            folded: Dict[str, float] = {}
            for value, share in (marginals.get(src) or {}).items():
                folded[mapping.get(value, "Other")] = (
                    folded.get(mapping.get(value, "Other"), 0.0) + share)
            marginals[new_dim] = {k: round(v, 6) for k, v in
                                  sorted(folded.items(), key=lambda x: -x[1])}
    for rec in drawn:
        for col, _nd, mapping in derived:
            raw = rec[col]
            rec.append(mapping.get(raw, "Other") if raw is not None else None)

    # Codebook per column, then one fixed-width row of codes per person.
    codes: List[List[str]] = []
    index: List[Dict[Any, int]] = []
    for col in range(len(dims)):
        seen: Dict[Any, int] = {}
        vals_col: List[str] = []
        for rec in drawn:
            v = rec[col]
            if v is not None and v not in seen:
                seen[v] = len(vals_col)
                vals_col.append(str(v))
        codes.append(vals_col)
        index.append(seen)
    packed = "".join(_encode_cell(index[c].get(rec[c]))
                     for rec in drawn for c in range(len(dims)))

    return {"pool": {"source_id": "us_pums_2023_1yr", "format": "packed_v1",
                     "dims": dims, "codes": codes, "n": len(drawn),
                     "packed": packed},
            "marginals": marginals,
            "stats": {"rows_read": read, "rows_eligible": kept,
                      "pool_size": len(drawn),
                      "population_represented": round(total_weight)}}


def audit(pool: Dict[str, Any], marginals: Dict[str, Dict[str, float]]) -> Dict[str, Any]:
    """Compare the sampled pool against the full-file weighted marginals.
    Total variation distance per dimension is the acceptance metric."""
    n = pool["n"] or 1
    d = len(pool["dims"])
    packed = pool["packed"]
    out: Dict[str, Any] = {}
    for i, dim in enumerate(pool["dims"]):
        got: Dict[str, float] = defaultdict(float)
        missing = 0
        column = pool["codes"][i]
        for row in range(n):
            ch = packed[row * d + i]
            if ch == NULL_CHAR:
                missing += 1
            else:
                got[column[_ALPHABET.index(ch)]] += 1.0 / n
        target = marginals.get(dim, {})
        keys = set(got) | set(target)
        tvd = 0.5 * sum(abs(got.get(k, 0.0) - target.get(k, 0.0)) for k in keys)
        out[dim] = {
            "total_variation_distance": round(tvd, 5),
            "missing_rate": round(missing / n, 5),
            "sample": {k: round(v, 5) for k, v in
                       sorted(got.items(), key=lambda x: -x[1])},
            "target": target,
        }
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--zip", required=True, help="path to csv_pus.zip")
    ap.add_argument("--size", type=int, default=20000, help="record pool size")
    ap.add_argument("--min-age", type=int, default=18,
                    help="drop minors: every topic we simulate is about people "
                         "who vote, consume or work (default 18)")
    ap.add_argument("--seed", type=int, default=20260811)
    args = ap.parse_args()

    zip_path = Path(args.zip)
    if not zip_path.exists():
        raise SystemExit(f"not found: {zip_path}")
    US.mkdir(parents=True, exist_ok=True)

    print(f"ACS PUMS → US deep layer  ({zip_path.name}, "
          f"{zip_path.stat().st_size/1048576:.0f} MB)", flush=True)
    built = compile_pums(zip_path, args.size, args.min_age, args.seed)
    pool, stats = built["pool"], built["stats"]

    (US / "sample.json").write_text(
        json.dumps(pool, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8")
    rep = audit(pool, built["marginals"])
    (US / "audit.json").write_text(
        json.dumps({"source_id": pool["source_id"], "stats": stats,
                    "dimensions": rep}, ensure_ascii=False, indent=2),
        encoding="utf-8")

    print(f"  wrote us/sample.json "
          f"({(US/'sample.json').stat().st_size/1048576:.1f} MB, "
          f"{pool['n']:,} records)", flush=True)
    worst = max(rep.items(), key=lambda x: x[1]["total_variation_distance"])
    print(f"  worst-dimension TVD: {worst[0]} = "
          f"{worst[1]['total_variation_distance']}", flush=True)

    mpath = PACK / "MANIFEST.json"
    manifest = json.loads(mpath.read_text(encoding="utf-8")) if mpath.exists() \
        else {"sources": []}
    manifest["sources"] = [s for s in manifest.get("sources", [])
                           if s.get("id") != pool["source_id"]]
    manifest["sources"].append({
        "id": pool["source_id"],
        "url": "https://www2.census.gov/programs-surveys/acs/data/pums/2023/"
               "1-Year/csv_pus.zip",
        "downloaded_at": date.today().isoformat(),
        "license": "US Census Bureau / US federal government work — public "
                   "domain; redistributable, including the records themselves",
        "reference_year": 2023,
        "scope": f"persons aged {args.min_age}+, all US states + DC + PR",
        "rows_in_source": stats["rows_read"],
        "rows_eligible": stats["rows_eligible"],
        "pool_size": stats["pool_size"],
        "population_represented": stats["population_represented"],
        "sampling": f"systematic PPS with replacement, probability "
                    f"proportional to PWGTP, seed={args.seed}; pool is "
                    f"self-weighting (no per-record weight is stored)",
        "storage": f"{pool['format']} — one code character per cell plus a "
                   f"shared codebook",
        "dimensions": pool["dims"],
        "artifact": "us/sample.json",
        "audit": "us/audit.json",
        "role": "US deep layer — a real record pool, so the joint distribution "
                "is preserved. This is what marginals alone cannot provide.",
    })
    manifest["generated_at"] = date.today().isoformat()
    mpath.write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                     encoding="utf-8")
    print(f"  MANIFEST updated ({len(manifest['sources'])} sources)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
