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
from collections import Counter, defaultdict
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
CIT = {"1": "Born in the US", "2": "Born in a US territory",
       "3": "Born abroad to US parents", "4": "Naturalized citizen",
       "5": "Not a US citizen"}

# FIPS → state. The 5-Year file is split across four CSVs by state, so no one
# member contains them all; the codebook is only complete after every member
# has been streamed.
STATE = {
    "01": "Alabama", "02": "Alaska", "04": "Arizona", "05": "Arkansas",
    "06": "California", "08": "Colorado", "09": "Connecticut",
    "10": "Delaware", "11": "District of Columbia", "12": "Florida",
    "13": "Georgia", "15": "Hawaii", "16": "Idaho", "17": "Illinois",
    "18": "Indiana", "19": "Iowa", "20": "Kansas", "21": "Kentucky",
    "22": "Louisiana", "23": "Maine", "24": "Maryland",
    "25": "Massachusetts", "26": "Michigan", "27": "Minnesota",
    "28": "Mississippi", "29": "Missouri", "30": "Montana",
    "31": "Nebraska", "32": "Nevada", "33": "New Hampshire",
    "34": "New Jersey", "35": "New Mexico", "36": "New York",
    "37": "North Carolina", "38": "North Dakota", "39": "Ohio",
    "40": "Oklahoma", "41": "Oregon", "42": "Pennsylvania",
    "44": "Rhode Island", "45": "South Carolina", "46": "South Dakota",
    "47": "Tennessee", "48": "Texas", "49": "Utah", "50": "Vermont",
    "51": "Virginia", "53": "Washington", "54": "West Virginia",
    "55": "Wisconsin", "56": "Wyoming", "72": "Puerto Rico",
}


def work_hours(code: str) -> Optional[str]:
    """WKHP is usual hours worked per week; it is blank for anyone who did not
    work in the last 12 months. Blank is a real answer here ("did not work"),
    not a refusal, so it maps to a value rather than to None."""
    raw = (code or "").strip()
    if not raw:
        return "Did not work"
    try:
        h = int(raw)
    except ValueError:
        return None
    if h < 35:
        return "Part time (<35h)"
    if h <= 44:
        return "Full time (35-44h)"
    return "Long hours (45h+)"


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
#
# `state`, `citizenship` and `work_hours` exist because record COUNT stopped
# buying anything. The first nine dimensions span 983,040 possible
# combinations, which a million records already fill at ~1 per cell; ten
# million of the same nine columns would hold the identical joint
# distribution, ten deep instead of one. State alone multiplies the cell space
# 52-fold, so the extra records land in cells that had no occupant at all —
# and "Texas vs California" becomes answerable, where before the finest
# geography on offer was one of four census regions.
DIMS = ["age", "sex", "region", "state", "education", "income", "employment",
        "ethnicity", "marital_status", "health_insurance", "citizenship",
        "work_hours"]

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


def _stream_records(zf: zipfile.ZipFile, members: List[str], min_age: int,
                    max_rows: int = 0):
    """Yield (encoded row, PWGTP) for every eligible person, streaming.

    max_rows caps rows read PER MEMBER, for smoke-testing the pipeline without
    two full passes over 10 GB. It is not a valid way to build a pool: the
    5-Year file is ordered by state, so a cap reads the alphabetical first
    slice of each member and the geography is not national.
    """
    for member in members:
        seen_here = 0
        with zf.open(member) as raw:
            stream = io.TextIOWrapper(raw, encoding="utf-8", errors="replace",
                                      newline="")
            reader = csv.reader(stream)
            header = next(reader)
            ix = {c: i for i, c in enumerate(header)}
            need = ["AGEP", "SEX", "REGION", "STATE", "SCHL", "PINCP",
                    "ADJINC", "ESR", "RAC1P", "HISP", "MAR", "HICOV", "CIT",
                    "WKHP", "PWGTP"]
            missing = [c for c in need if c not in ix]
            if missing:
                raise SystemExit(f"{member}: missing columns {missing}")
            for row in reader:
                seen_here += 1
                if max_rows and seen_here > max_rows:
                    break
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
                    STATE.get(row[ix["STATE"]]),
                    edu(row[ix["SCHL"]]),
                    income_band(row[ix["PINCP"]], row[ix["ADJINC"]]),
                    ESR.get(row[ix["ESR"]]),
                    ethnicity(row[ix["RAC1P"]], row[ix["HISP"]]),
                    MAR.get(row[ix["MAR"]]),
                    HICOV.get(row[ix["HICOV"]]),
                    CIT.get(row[ix["CIT"]]),
                    work_hours(row[ix["WKHP"]]),
                ], w


def compile_pums(zip_path: Path, k: int, min_age: int, seed: int,
                 max_rows: int = 0) -> Dict[str, Any]:
    """Two passes: measure the population, then draw a PPS sample of size k.

    Systematic probability-proportional-to-size sampling WITH replacement,
    rather than a weighted reservoir. A reservoir draws each source record at
    most once, so once k approaches a sizeable fraction of the file the sample
    saturates and drifts back toward the UNWEIGHTED distribution — at k=1M out
    of 2.76M records that pushed the age error from 0.005 to 0.025. Sampling
    with replacement stays exactly weight-proportional at any k, and duplicates
    are harmless here because only 14 coarse attributes are retained: two
    "identical" rows were never distinguishable in the first place.

    Pass 2 encodes into per-column byte buffers as it draws, never building a
    list of records. At k=10M a list of 12-cell Python lists costs upwards of
    2 GB resident; twelve bytearrays cost exactly k bytes each — 120 MB — and
    are already in the on-disk layout, so nothing is re-encoded afterwards.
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
    for rec, w in _stream_records(zf, members, min_age, max_rows):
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

    # Codebook from the FULL file, not from the sample: pass 2 has to encode
    # each draw the moment it is made, and a value first seen at row 9,000,000
    # cannot be allowed to shift the codes assigned at row 1. Ordering by
    # descending weight also makes the code assignment deterministic across
    # rebuilds instead of dependent on the order rows happen to be drawn.
    codes: List[List[str]] = []
    index: List[Dict[Any, int]] = []
    for dim in DIMS:
        vals = sorted(totals.get(dim, {}).items(), key=lambda x: (-x[1], x[0]))
        codes.append([str(v) for v, _w in vals])
        index.append({v: i for i, (v, _w) in enumerate(vals)})
        if len(vals) > len(_ALPHABET):
            raise SystemExit(f"{dim}: {len(vals)} values exceeds the packed "
                             f"alphabet ({len(_ALPHABET)})")

    print(f"  pass 2/2 — drawing {k:,} PPS samples from "
          f"{kept:,} records ({round(total_weight):,} people)", flush=True)
    # value → output byte, resolved once per column. The inner loop runs k *
    # len(DIMS) times (120 million at k=10M), so it must not re-derive a code
    # per cell; a dict hit and a bytearray append is all that is left.
    null_b = NULL_CHAR.encode("ascii")[0]
    bmaps: List[Dict[Any, int]] = [
        {v: _ALPHABET[i].encode("ascii")[0] for v, i in idx.items()}
        for idx in index]

    cols: List[bytearray] = [bytearray() for _ in DIMS]
    colrange = list(range(len(DIMS)))
    step = total_weight / float(k)
    target = rng.random() * step        # random start keeps the draw unbiased
    cum = 0.0
    drawn = 0
    cells: List[int] = []
    for rec, w in _stream_records(zf, members, min_age, max_rows):
        if rec is None:
            continue
        cum += w
        if cum < target:                # not selected — never encode it
            continue
        cells = [bmaps[c].get(rec[c], null_b) for c in colrange]
        # A row heavy enough to span several sampling intervals is drawn more
        # than once; encode it once and append the same cells each time.
        while cum >= target and drawn < k:
            for c in colrange:
                cols[c].append(cells[c])
            drawn += 1
            target += step
        if drawn >= k:
            break
    while drawn < k and cells:          # rounding tail
        for c in colrange:
            cols[c].append(cells[c])
        drawn += 1

    return _assemble(cols, codes, totals, total_weight, read, kept,
                     skipped_weight)


def _assemble(cols: List[bytearray], codes: List[List[str]],
              totals: Dict[str, Dict[str, float]],
              total_weight: float, read: int, kept: int,
              skipped_weight: int) -> Dict[str, Any]:
    """Column strings + codebook + the audit reference marginals."""
    print(f"  read {read:,} rows → {kept:,} eligible; "
          f"{skipped_weight:,} zero-weight rows dropped", flush=True)
    # The draw was weight-proportional, so the pool is self-weighting: every
    # retained record carries equal weight and no weight column is stored.
    marginals = {d: {k2: round(v / total_weight, 6)
                     for k2, v in sorted(vals.items(), key=lambda x: -x[1])}
                 for d, vals in totals.items()}

    # Coarse reporting groups are NOT stored. Under packed_v1 they were baked
    # in because rewriting a row-major string at start-up was unaffordable;
    # column-major makes each one a single str.translate() over its source
    # column, so five columns' worth of disk (50 MB at k=10M) buys nothing.
    # Their reference marginals are still folded here, for the audit.
    for src, (new_dim, mapping) in _coarse_maps().items():
        if src not in DIMS or new_dim in DIMS:
            continue
        folded: Dict[str, float] = {}
        for value, share in (marginals.get(src) or {}).items():
            key = mapping.get(value, "Other")
            folded[key] = folded.get(key, 0.0) + share
        marginals[new_dim] = {k: round(v, 6) for k, v in
                              sorted(folded.items(), key=lambda x: -x[1])}

    n = len(cols[0]) if cols else 0
    return {"pool": {"source_id": "us_pums_2023_5yr", "format": "packed_v2",
                     "dims": list(DIMS), "codes": codes, "n": n,
                     "columns": {d: f"col/{d}.col" for d in DIMS}},
            "column_data": {d: cols[i].decode("ascii")
                            for i, d in enumerate(DIMS)},
            "marginals": marginals,
            "stats": {"rows_read": read, "rows_eligible": kept,
                      "pool_size": n,
                      "population_represented": round(total_weight)}}


def audit(pool: Dict[str, Any], column_data: Dict[str, str],
          marginals: Dict[str, Dict[str, float]]) -> Dict[str, Any]:
    """Compare the sampled pool against the full-file weighted marginals.
    Total variation distance per dimension is the acceptance metric."""
    n = pool["n"] or 1
    out: Dict[str, Any] = {}
    for i, dim in enumerate(pool["dims"]):
        column = pool["codes"][i]
        col = column_data[dim]
        # Counter over a whole column at C speed. Per-row indexing cost 90
        # seconds a dimension at k=10M; this is under one.
        counts = Counter(col)
        missing = counts.pop(NULL_CHAR, 0)
        got: Dict[str, float] = {}
        for ch, c in counts.items():
            idx = _ALPHABET.index(ch)
            if 0 <= idx < len(column):
                got[column[idx]] = got.get(column[idx], 0.0) + c / n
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
    ap.add_argument("--out", default=None,
                    help="write the pool here instead of backend/data/"
                         "population/us (keeps a smoke test off the real pack)")
    ap.add_argument("--max-rows", type=int, default=0,
                    help="smoke test only: cap rows read per CSV member. "
                         "Produces a geographically invalid pool.")
    args = ap.parse_args()

    zip_path = Path(args.zip)
    if not zip_path.exists():
        raise SystemExit(f"not found: {zip_path}")
    global US
    if args.out:
        US = Path(args.out)
    US.mkdir(parents=True, exist_ok=True)

    print(f"ACS PUMS → US deep layer  ({zip_path.name}, "
          f"{zip_path.stat().st_size/1048576:.0f} MB)", flush=True)
    built = compile_pums(zip_path, args.size, args.min_age, args.seed,
                         args.max_rows)
    pool, stats = built["pool"], built["stats"]

    # One file per column. Splitting is not only about GitHub's 100 MB limit:
    # a column is the unit the loader and the sampler both work in, so adding
    # a dimension later writes one new file instead of rewriting the pool, and
    # start-up costs a read() per column with no JSON parse over 120 MB.
    coldir = US / "col"
    coldir.mkdir(parents=True, exist_ok=True)
    for stale in coldir.glob("*.col"):
        if stale.stem not in pool["dims"]:
            stale.unlink()          # a dimension that was dropped, not kept
    for dim, text in built["column_data"].items():
        (coldir / f"{dim}.col").write_text(text, encoding="ascii")
    (US / "sample.json").write_text(
        json.dumps(pool, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8")
    rep = audit(pool, built["column_data"], built["marginals"])
    (US / "audit.json").write_text(
        json.dumps({"source_id": pool["source_id"], "stats": stats,
                    "dimensions": rep}, ensure_ascii=False, indent=2),
        encoding="utf-8")

    total_mb = sum(p.stat().st_size for p in coldir.glob("*.col")) / 1048576
    print(f"  wrote {len(pool['dims'])} columns "
          f"({total_mb:.1f} MB total, {pool['n']:,} records)", flush=True)
    worst = max(rep.items(), key=lambda x: x[1]["total_variation_distance"])
    print(f"  worst-dimension TVD: {worst[0]} = "
          f"{worst[1]['total_variation_distance']}", flush=True)

    if args.max_rows:
        print("  --max-rows set: partial pool, MANIFEST left untouched",
              flush=True)
        return 0

    mpath = PACK / "MANIFEST.json"
    manifest = json.loads(mpath.read_text(encoding="utf-8")) if mpath.exists() \
        else {"sources": []}
    manifest["sources"] = [s for s in manifest.get("sources", [])
                           if s.get("id") != pool["source_id"]]
    manifest["sources"].append({
        "id": pool["source_id"],
        "url": "https://www2.census.gov/programs-surveys/acs/data/pums/2023/"
               "5-Year/csv_pus.zip",
        "downloaded_at": date.today().isoformat(),
        "license": "US Census Bureau / US federal government work — public "
                   "domain; redistributable, including the records themselves",
        "reference_year": 2023,
        "reference_period": "2019-2023 (ACS 5-year)",
        # NOT "+ PR": the Census ships Puerto Rico person records in a separate
        # archive (csv_pur.zip) that this build never reads, so the pool holds
        # 50 states + DC. The REGION map below still carries code 9 for when
        # that file is added; until then it never fires, and the manifest said
        # PR was covered for two builds while no PR record existed.
        "scope": f"persons aged {args.min_age}+, 50 US states + DC "
                 f"(Puerto Rico is a separate Census file, not included)",
        "rows_in_source": stats["rows_read"],
        "rows_eligible": stats["rows_eligible"],
        "pool_size": stats["pool_size"],
        "population_represented": stats["population_represented"],
        "sampling": f"systematic PPS with replacement, probability "
                    f"proportional to PWGTP, seed={args.seed}; pool is "
                    f"self-weighting (no per-record weight is stored)",
        "storage": f"{pool['format']} — one code character per cell plus a "
                   f"shared codebook, stored one file per column",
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
