"""Emit the frontend atlas for the POPULATION page: one row per country the
population pack actually covers, with a centroid to plot it at.

WHY A GENERATED FILE
--------------------
The marketing page is unauthenticated and must paint immediately, so it cannot
call the population API. But hand-typing 237 rows would drift from the pack the
moment the pack is rebuilt, and the page's whole claim is that its globe shows
REAL coverage. So the atlas is generated from the same files the runtime reads
(`_global/age_sex_by_country.json` + the per-country deep pools), and carries
the pack version so a stale atlas is visible rather than silent.

TIERS — the distinction the page is built to communicate
--------------------------------------------------------
  deep        a redistributable individual-record pool exists, so the joint
              distribution survives. Detected by a per-country directory under
              the pack root holding sample.json + audit.json. Today that is the
              US alone: ACS PUMS is essentially the only microdata that may be
              redistributed (see population_pack.py's Tier B note).
  structural  a real UN WPP age x sex cross-tab exists — two observed
              dimensions, everything else estimated downstream.

The asymmetry is the point. Do not "upgrade" a structural country to deep to
make the globe look busier; that would contradict the pack's own first
principle ("Marginals cannot substitute for microdata").

CENTROIDS
---------
Joined from two vendored public sources in `_raw/`:
  geo_country_centroids.geojson  gavinr/world-countries-centroids (precise, ISO2)
  geo_iso3_latlon.json           eesur/country-codes-lat-long (ISO3, whole degrees)
The first is preferred; the second supplies ISO2->ISO3 and a fallback. Seven
codes appear in neither and are listed literally below.

Usage:  python backend/scripts/build_population_atlas.py
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[2]
PACK = ROOT / "backend" / "data" / "population"
OUT = ROOT / "src" / "data" / "population_atlas.js"

# Codes carried by the UN list but absent from both public centroid sets.
# Values are the conventional centroid of the territory; at globe scale each of
# these is a single dot, so degree-level precision is beyond what is rendered.
MANUAL_CENTROIDS = {
    "SSD": (7.5, 30.0),      # South Sudan — independent after both sets were cut
    "XKX": (42.6, 20.9),     # Kosovo — no ISO 3166-1 assignment, UN uses XKX
    "BES": (12.18, -68.24),  # Bonaire, Sint Eustatius and Saba
    "CUW": (12.17, -68.99),  # Curacao
    "BLM": (17.90, -62.83),  # Saint Barthelemy
    "MAF": (18.08, -63.05),  # Saint Martin (French part)
    "SXM": (18.03, -63.05),  # Sint Maarten (Dutch part)
}

# Directory name under the pack root -> ISO3, for the deep pools.
DEEP_DIR_ISO3 = {"us": "USA"}


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def build_centroids() -> dict:
    ees = _load(PACK / "_raw" / "geo_iso3_latlon.json")["ref_country_codes"]
    a2_to_a3 = {r["alpha2"]: r["alpha3"] for r in ees}
    coords = {r["alpha3"]: (float(r["latitude"]), float(r["longitude"])) for r in ees}

    # Precise centroids win over the whole-degree fallback.
    gav = _load(PACK / "_raw" / "geo_country_centroids.geojson")["features"]
    for f in gav:
        a3 = a2_to_a3.get((f.get("properties") or {}).get("ISO"))
        if a3:
            lon, lat = f["geometry"]["coordinates"]
            coords[a3] = (float(lat), float(lon))

    coords.update(MANUAL_CENTROIDS)
    return coords


def deep_pools() -> dict:
    """ISO3 -> audit summary for every country with an individual-record pool."""
    out = {}
    for d, iso3 in DEEP_DIR_ISO3.items():
        audit = PACK / d / "audit.json"
        if not audit.exists():
            continue
        a = _load(audit)
        dims = a.get("dimensions") or {}
        stats = a.get("stats") or {}
        out[iso3] = {
            "source_id": a.get("source_id"),
            # The deep layer cuts at 18 while the structural one cuts at 20;
            # the page states both rather than implying one shared scope.
            "scope": _scope_for(a.get("source_id")),
            "dimensions": sorted(dims),
            "pool_size": stats.get("pool_size"),
            "rows_read": stats.get("rows_read"),
            "population_represented": stats.get("population_represented"),
            # Worst per-dimension divergence from the source distribution — the
            # honest headline for pool fidelity.
            "max_tvd": max((v.get("total_variation_distance") or 0) for v in dims.values()) if dims else None,
        }
    return out


def _scope_for(source_id: Optional[str]) -> Optional[str]:
    """The source's own scope line, straight from the pack manifest."""
    manifest = _load(PACK / "MANIFEST.json")
    for s in manifest.get("sources") or []:
        if s.get("id") == source_id:
            return s.get("scope")
    return None


def main() -> None:
    glob = _load(PACK / "_global" / "age_sex_by_country.json")
    manifest = _load(PACK / "MANIFEST.json")
    countries = glob["countries"]
    coords = build_centroids()
    deep = deep_pools()

    rows, missing = [], []
    adults_total = 0
    for iso3, rec in sorted(countries.items(), key=lambda kv: -(kv[1].get("total") or 0)):
        ll = coords.get(iso3)
        if not ll:
            missing.append((iso3, rec.get("name")))
            continue
        lat, lon = ll
        # Adults only. The structural layer starts at the 20-24 band (see
        # population_pack._WPP_AGE_MAP), so the ~2.7bn people under 20 in the
        # UN totals are counted by the source but can never be simulated —
        # publishing the all-ages figure would overstate reach by a third.
        adults = 0
        for band in rec.get("age_sex") or []:
            head = str(band.get("age") or "").split("-")[0].replace("+", "")
            try:
                lo = int(head)
            except ValueError:
                continue
            if lo >= 20:
                adults += int(band.get("m") or 0) + int(band.get("f") or 0)
        adults_total += adults
        rows.append({
            "c": iso3,
            "n": rec.get("name"),
            "y": round(lat, 3),
            "x": round(lon, 3),
            "p": adults,
            "t": 2 if iso3 in deep else 1,
        })

    if missing:
        raise SystemExit(f"no centroid for {len(missing)} countries: {missing}")

    us = deep.get("USA") or {}
    meta = {
        "packVersion": manifest.get("pack_version"),
        "generatedAt": manifest.get("generated_at"),
        "referenceYear": glob.get("reference_year"),
        "structuralSource": glob.get("source_id"),
        "deepSource": us.get("source_id"),
        "countries": len(rows),
        "deepCount": sum(1 for r in rows if r["t"] == 2),
        # Computed here, not summed in the page: every other figure on that
        # page is generated from the pack, and one hand-rolled total would
        # silently stop tracking a change in the pack's age scope.
        "adultsRepresented": adults_total,
        "structuralScope": "persons aged 20+ (UN 5-year bands)",
        "deepScope": (us.get("scope") or "persons aged 18+"),
        "structuralDims": ["age", "sex"],
        "deepDims": us.get("dimensions") or [],
        "deepPoolSize": us.get("pool_size"),
        "deepRowsRead": us.get("rows_read"),
        "deepPopulationRepresented": us.get("population_represented"),
        "deepMaxTvd": us.get("max_tvd"),
        "principles": manifest.get("principles") or [],
        "sources": [{"id": s.get("id"), "url": s.get("url")} for s in (manifest.get("sources") or [])],
    }

    body = [
        "// GENERATED by backend/scripts/build_population_atlas.py — do not edit.",
        "// Regenerate after rebuilding the population pack; ATLAS_META.packVersion",
        "// is what tells you this file has gone stale.",
        "//",
        "// `t` is the coverage tier: 2 = individual-record pool (joint distribution",
        "// preserved), 1 = UN age x sex cross-tab only (two observed dimensions).",
        "// Coordinates are country centroids, degrees.",
        "",
        f"export const ATLAS_META = {json.dumps(meta, ensure_ascii=False, indent=2)};",
        "",
        "export const COUNTRIES = [",
    ]
    for r in rows:
        body.append(
            f'  {{ c: "{r["c"]}", n: {json.dumps(r["n"], ensure_ascii=False)}, '
            f'y: {r["y"]}, x: {r["x"]}, p: {r["p"]}, t: {r["t"]} }},'
        )
    body.append("];")
    body.append("")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(body), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    print(f"  countries {len(rows)}  deep {meta['deepCount']}  "
          f"structural {len(rows) - meta['deepCount']}")
    print(f"  pack {meta['packVersion']}  wpp {meta['referenceYear']}  "
          f"deep dims {len(meta['deepDims'])}")


if __name__ == "__main__":
    main()
