#!/usr/bin/env python3
"""Build the vendored population pack from public statistical sources.

Run this OFFLINE and commit the compiled output. The backend never calls these
APIs at runtime: api.census.gov is unreachable from CN networks, and a runtime
fetch would also make a run irreproducible ("which vintage did that report
use?"). The pack is small enough to live in git; the MANIFEST records where
every number came from.

    python scripts/build_population_pack.py               # all global sources
    python scripts/build_population_pack.py --skip-wpp    # World Bank only

Raw downloads land in backend/data/population/_raw/ (gitignored). Compiled
artifacts land in backend/data/population/ and ARE committed.

Layers produced here (see docs/POPULATION_ANCHORING_PLAN.md):
  - _global/age_sex_by_country.json  — UN WPP 2024, the shallow global layer
  - _global/country_indicators.json  — World Bank WDI country context
The deep layer (US ACS PUMS record pool) is built by a separate step because
census.gov sits behind a Cloudflare challenge and needs a manual download.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "backend" / "data" / "population"
RAW = PACK / "_raw"
GLOBAL = PACK / "_global"

UA = "Mozilla/5.0 (compatible; lokafish-population-pack/1.0)"

WPP_URL = ("https://population.un.org/wpp/assets/Excel%20Files/"
           "1_Indicator%20(Standard)/CSV_FILES/"
           "WPP2024_PopulationByAge5GroupSex_Medium.csv.gz")
WPP_REFERENCE_YEAR = 2024
# WPP publishes population counts in THOUSANDS; we store persons.
WPP_UNIT_SCALE = 1000

WB_BASE = "https://api.worldbank.org/v2/country/all/indicator"
WB_INDICATORS = {
    "population_total":        "SP.POP.TOTL",
    "urban_population_pct":    "SP.URB.TOTL.IN.ZS",
    "gdp_per_capita_usd":      "NY.GDP.PCAP.CD",
    "life_expectancy_years":   "SP.DYN.LE00.IN",
    # NY.GNP.PCAP.CD and SL.TLF.CACT.ZS return a server-side "Request Error"
    # from the WDI API as of 2026-08-11 (their bug, not ours). Indicators that
    # fail are skipped and recorded in the MANIFEST rather than faked.
    "labor_participation_pct": "SL.TLF.CACT.ZS",
}


def _fetch(url: str, dest: Path, force: bool = False) -> Path:
    """Download once and cache — reruns are cheap and offline-friendly.

    curl first, urllib as fallback: urllib stalls indefinitely on
    population.un.org from CN networks while curl completes in seconds
    (same URL, same host) — most likely TLS/redirect handling.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0 and not force:
        print(f"  cached  {dest.name} ({dest.stat().st_size/1048576:.1f} MB)", flush=True)
        return dest
    print(f"  fetching {url}", flush=True)
    if shutil.which("curl"):
        rc = subprocess.call(["curl", "-sSL", "--max-time", "600",
                              "-A", UA, "-o", str(dest), url])
        if rc == 0 and dest.exists() and dest.stat().st_size > 0:
            print(f"  saved   {dest.name} "
                  f"({dest.stat().st_size/1048576:.1f} MB)", flush=True)
            return dest
        print(f"  curl failed (rc={rc}), falling back to urllib", flush=True)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=600) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f)
    print(f"  saved   {dest.name} ({dest.stat().st_size/1048576:.1f} MB)", flush=True)
    return dest


def build_wpp(force: bool = False) -> Dict[str, Any]:
    """UN WPP → {ISO3: {name, total, age_sex: [{age, m, f}]}} for one year.

    Only rows with LocTypeName == 'Country/Area' are kept: the file also
    carries regional aggregates ('ADB region: Central and West Asia') which
    would double-count if mixed in with countries.
    """
    src = _fetch(WPP_URL, RAW / "wpp2024_age5_sex.csv.gz", force)
    countries: Dict[str, Any] = {}
    rows_read = rows_kept = 0
    with gzip.open(src, "rt", encoding="utf-8-sig", errors="replace") as fh:
        for row in csv.DictReader(fh):
            rows_read += 1
            if row.get("LocTypeName") != "Country/Area":
                continue
            try:
                if int(float(row.get("Time") or 0)) != WPP_REFERENCE_YEAR:
                    continue
            except (TypeError, ValueError):
                continue
            iso = (row.get("ISO3_code") or "").strip()
            if not iso:
                continue
            rows_kept += 1
            entry = countries.setdefault(iso, {
                "name": row.get("Location") or iso, "total": 0, "age_sex": []})

            def num(key: str) -> int:
                try:
                    return int(round(float(row.get(key) or 0) * WPP_UNIT_SCALE))
                except (TypeError, ValueError):
                    return 0

            m, f = num("PopMale"), num("PopFemale")
            entry["age_sex"].append({"age": row.get("AgeGrp") or "", "m": m, "f": f})
            entry["total"] += m + f

    for entry in countries.values():   # keep bands in ascending age order
        entry["age_sex"].sort(key=lambda b: _age_sort_key(b["age"]))

    print(f"  parsed {rows_read:,} rows → {len(countries)} countries "
          f"({rows_kept:,} kept for {WPP_REFERENCE_YEAR})")
    return {
        "source_id": "un_wpp_2024",
        "reference_year": WPP_REFERENCE_YEAR,
        "unit": "persons",
        "countries": countries,
    }


def _age_sort_key(band: str) -> int:
    head = band.split("-")[0].replace("+", "").strip()
    try:
        return int(head)
    except ValueError:
        return 999


def build_worldbank(force: bool = False) -> Dict[str, Any]:
    """World Bank WDI → {ISO3: {indicator: {value, year}}}, latest non-null.

    One indicator failing must not sink the build: the WDI API intermittently
    answers with an HTML error page for individual indicators. Those are
    skipped and recorded, never substituted with a guess.
    """
    out: Dict[str, Dict[str, Any]] = {}
    ok: Dict[str, str] = {}
    unavailable: List[Dict[str, str]] = []
    for name, code in WB_INDICATORS.items():
        url = f"{WB_BASE}/{code}?format=json&per_page=20000&mrnev=1"
        dest = RAW / f"wb_{code}.json"
        try:
            _fetch(url, dest, force)
            # utf-8-sig: the WDI API emits a BOM on some indicators, not others.
            payload = json.loads(dest.read_text(encoding="utf-8-sig"))
        except (json.JSONDecodeError, OSError, urllib.error.URLError) as e:
            print(f"  {name:24s} SKIPPED — {type(e).__name__}", flush=True)
            unavailable.append({"indicator": name, "code": code,
                                "reason": f"{type(e).__name__}: source returned "
                                          "a non-JSON error response"})
            dest.unlink(missing_ok=True)   # never cache a poisoned response
            continue
        rows: List[dict] = payload[1] if len(payload) > 1 and payload[1] else []
        kept = 0
        for r in rows:
            iso = (r.get("countryiso3code") or "").strip()
            val = r.get("value")
            if not iso or val is None:
                continue
            out.setdefault(iso, {})[name] = {"value": val, "year": r.get("date")}
            kept += 1
        ok[name] = code
        print(f"  {name:24s} {kept:4d} countries", flush=True)
    return {"source_id": "worldbank_wdi", "countries": out,
            "indicators": ok, "unavailable": unavailable}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--skip-wpp", action="store_true")
    ap.add_argument("--skip-worldbank", action="store_true")
    ap.add_argument("--force", action="store_true", help="re-download raw files")
    args = ap.parse_args()

    GLOBAL.mkdir(parents=True, exist_ok=True)
    sources: List[Dict[str, Any]] = []
    today = date.today().isoformat()

    if not args.skip_wpp:
        print("UN World Population Prospects 2024")
        wpp = build_wpp(args.force)
        path = GLOBAL / "age_sex_by_country.json"
        path.write_text(json.dumps(wpp, ensure_ascii=False, separators=(",", ":")),
                        encoding="utf-8")
        print(f"  wrote {path.relative_to(ROOT)} "
              f"({path.stat().st_size/1024:.0f} KB)\n")
        sources.append({
            "id": "un_wpp_2024",
            "url": WPP_URL,
            "downloaded_at": today,
            "license": "UN Population Division — open, attribution required "
                       "(verify terms on the download page before commercial use)",
            "reference_year": WPP_REFERENCE_YEAR,
            "unit": "persons (source publishes thousands; scaled by 1000 here)",
            "scope": "Country/Area rows only — regional aggregates excluded",
            "countries": len(wpp["countries"]),
            "artifact": "_global/age_sex_by_country.json",
            "role": "shallow global layer + calibration targets. Marginals only "
                    "— carries NO individual records, so it cannot supply a "
                    "joint distribution.",
        })

    if not args.skip_worldbank:
        print("World Bank WDI")
        wb = build_worldbank(args.force)
        path = GLOBAL / "country_indicators.json"
        path.write_text(json.dumps(wb, ensure_ascii=False, separators=(",", ":")),
                        encoding="utf-8")
        print(f"  wrote {path.relative_to(ROOT)} "
              f"({path.stat().st_size/1024:.0f} KB)\n")
        sources.append({
            "id": "worldbank_wdi",
            "url": f"{WB_BASE}/<indicator>?format=json&mrnev=1",
            "indicators": wb["indicators"],
            "unavailable": wb["unavailable"],
            "downloaded_at": today,
            "license": "CC BY 4.0 (World Bank open data)",
            "countries": len(wb["countries"]),
            "artifact": "_global/country_indicators.json",
            "role": "country context (urbanisation, income, life expectancy)",
        })

    manifest_path = PACK / "MANIFEST.json"
    existing = {}
    if manifest_path.exists():
        try:
            existing = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            existing = {}
    # Keep sources this run did not rebuild (e.g. a manually built PUMS layer).
    rebuilt = {s["id"] for s in sources}
    merged = [s for s in existing.get("sources", []) if s.get("id") not in rebuilt]
    merged.extend(sources)

    manifest = {
        "pack_version": f"{date.today().strftime('%Y.%m')}.1",
        "generated_at": today,
        "generator": "scripts/build_population_pack.py",
        "principles": [
            "Missing values stay missing — never imputed.",
            "Marginals (WPP/WDI) cannot substitute for microdata: only a record "
            "pool preserves the joint distribution.",
            "Anything not sampled from a source is tagged LLM_ESTIMATED "
            "downstream and must stay distinguishable in the report.",
        ],
        "sources": merged,
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                             encoding="utf-8")
    print(f"wrote {manifest_path.relative_to(ROOT)} ({len(merged)} sources)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
