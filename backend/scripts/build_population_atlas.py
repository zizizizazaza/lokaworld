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
import random
import re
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

# Must match scripts/build_pums_layer.py — the packed pool's cell encoding.
_ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"

# UN five-year bands -> the deep pool's band labels. Mirrors
# population_pack._WPP_AGE_MAP, which is what the runtime samples with; the
# page must fold the world the same way the simulation does or the two would
# describe different populations.
WPP_TO_BAND = {
    "20-24": "18-24", "25-29": "25-34", "30-34": "25-34",
    "35-39": "35-44", "40-44": "35-44", "45-49": "45-54", "50-54": "45-54",
    "55-59": "55-64", "60-64": "55-64", "65-69": "65-74", "70-74": "65-74",
    "75-79": "75-84", "80-84": "75-84", "85-89": "85+", "90-94": "85+",
    "95-99": "85+", "100+": "85+",
}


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


# Dimensions the pool holds and the PAGE does not draw. They stay in the pack
# and stay available to every simulation; this list governs one marketing
# screen and nothing else.
#
# citizenship: two reasons, neither of them concealment — the page states in
# its colophon that the records are US, so what it chooses to feature is a free
# editorial call. First, it is the flattest band on the screen (81/9/8/1/0.7 is
# one block and four slivers, showing no distribution at all). Second,
# immigration status is a sensitive attribute to isolate and label on a public
# page, and "Not a US citizen — 7.7%" invites a reading of the product that a
# demographic inventory does not need to invite.
#
# Note what this does NOT do: it does not make the screen less US-specific.
# state, region, ethnicity (US Census race coding) and health insurance each
# give that away just as plainly. Anyone hiding the pool's nationality would
# have to remove all of them, and then the screen would have nothing left to
# show — which is the argument for saying it in the colophon instead.
PAGE_HIDDEN = {"citizenship"}


def split_dims(dims):
    """Split the audit's dimension list into distinct VARIABLES and the ones
    that also carry a coarse recode.

    ACS PUMS is banded twice for several variables — `age` has 8 bands and
    `age_group` folds them into 4; likewise income (8 -> 4) and education
    (6 -> 4). A `<name>_group` alongside its `<name>` is the SAME observation
    re-banded, not a second thing we know about the person.

    This matters more here than it would elsewhere. The page compares this pool
    against the structural layer's two dimensions, and the structural layer has
    no derived recodes — so counting the recodes on one side only would compare
    14 against 2 when the like-for-like number is 9 against 2. Padding the
    headline on a page whose argument is "we do not overstate what we have"
    would be self-defeating, and the list is printed right there for anyone to
    check.

    Returns (variables, variables_that_also_have_a_grouping).
    """
    names = [d for d in dims if d not in PAGE_HIDDEN]
    base = [d for d in names if not d.endswith("_group")]
    grouped = sorted(d[:-len("_group")] for d in names
                     if d.endswith("_group") and d[:-len("_group")] in base)
    return sorted(base), grouped


# Scales whose natural order is neither alphabetical nor numeric. Values absent
# from a list keep their pool order at the end, so a pack that adds a category
# degrades to "unsorted", never to "dropped".
ORDINAL_RANK = {
    "education": ["Less than high school", "High school", "Some college",
                  "Associate", "Bachelor", "Graduate"],
    "employment": ["Employed", "Unemployed", "Not in labor force",
                   "Armed forces"],
    "marital_status": ["Never married", "Married", "Separated", "Divorced",
                       "Widowed"],
    "health_insurance": ["Insured", "Uninsured"],
    "region": ["Northeast", "Midwest", "South", "West"],
}


def _pool_values(pool_dir: str, wanted: list) -> dict:
    """{dimension: [its category labels]} read from the pool's own codebook.

    Order comes from the pool, which is first-seen order, so it is sorted here
    only where the labels carry an obvious sequence (age, income): a reader
    scanning "85+ / 18-24 / 45-54" reads noise, not a scale.
    """
    sample = PACK / pool_dir / "sample.json"
    if not sample.exists():
        return {}
    data = _load(sample)
    dims, codes = data.get("dims") or [], data.get("codes") or []
    # Real population share per category, so the page can draw each attribute
    # as a proportional band instead of a row of equal boxes. Same numbers the
    # audit scores the pool against — the picture IS the data, not a sketch of
    # it, which is the only kind of chart this page has any business showing.
    audit = PACK / pool_dir / "audit.json"
    shares = {}
    if audit.exists():
        for dim, rec in (_load(audit).get("dimensions") or {}).items():
            tgt = rec.get("target") or rec.get("sample") or {}
            if tgt:
                shares[dim] = tgt
    out = {}
    for dim in wanted:
        if dim not in dims:
            continue
        i = dims.index(dim)
        vals = list(codes[i]) if i < len(codes) else []
        # Ordinal scales are stored in first-seen order, which reads as noise
        # when printed as a row of chips ("High school, Some college, Less than
        # high school"). Rank them so the row is a scale the eye can follow.
        if dim in ORDINAL_RANK:
            rank = ORDINAL_RANK[dim]
            vals.sort(key=lambda v: rank.index(v) if v in rank else len(rank))
        elif dim in ("age", "income"):
            def start(v: str) -> float:
                m = re.search(r"(\d+)", str(v).replace(",", ""))
                if not m:
                    return -1.0        # "No income / loss" sorts first
                n = float(m.group(1))
                return n * 1000 if "k" in str(v).lower() else n
            vals.sort(key=start)
        pct = shares.get(dim) or {}
        out[dim] = [{"v": v, "s": round(pct.get(v, 0.0), 5)} for v in vals]
    return out


def _draw_sample(pool_dir: str, ordered: dict, k: int, seed: int) -> dict:
    """A few hundred whole records, for the page to deal one at a time.

    The page claims individual records; a reader can take that on trust or be
    shown one. Shipping a handful makes the claim checkable in a click, and
    what arrives is a person the Census Bureau actually interviewed rather
    than a persona generated to look like one — which is the entire difference
    between this pack and the vendors it sits next to.

    Records are stored as indices into the value lists already in the atlas, so
    a few hundred cost a few KB rather than repeating every label.
    """
    sample = PACK / pool_dir / "sample.json"
    if not sample.exists() or not ordered:
        return {}
    data = _load(sample)
    dims, codes = data.get("dims") or [], data.get("codes") or []
    n, width = int(data.get("n") or 0), len(dims)
    packed = data.get("packed") or ""
    # packed_v2 keeps one file per column; read only the columns this card
    # shows rather than pulling ~120 MB in to sample a few hundred rows.
    coldata: dict = {}
    if data.get("format") == "packed_v2":
        for dim in dims:
            if dim not in ordered:
                continue
            rel = (data.get("columns") or {}).get(dim) or f"col/{dim}.col"
            path = PACK / pool_dir / rel
            if path.exists():
                coldata[dim] = path.read_text(encoding="ascii").strip()
        if coldata:
            n = min(n, min(len(v) for v in coldata.values()))
    if not (packed or coldata) or not n:
        return {}
    fields = [d for d in ordered if d in dims and (not coldata or d in coldata)]
    # value -> its position in the atlas's (re-ordered) list for that field
    lookup = {d: {c["v"]: i for i, c in enumerate(ordered[d])} for d in fields}
    cols = {d: dims.index(d) for d in fields}
    rng = random.Random(seed)
    rows, ids = [], []
    for _ in range(min(k, n)):
        r = rng.randrange(n)
        ids.append(r)          # the row's real position in the pool
        row = []
        for d in fields:
            ch = coldata[d][r] if coldata else packed[r * width + cols[d]]
            if ch == "-":
                row.append(-1)
                continue
            idx = _ALPHABET.index(ch)
            label = codes[cols[d]][idx] if idx < len(codes[cols[d]]) else None
            row.append(lookup[d].get(label, -1))
        rows.append(row)
    # `ids` let the card name the row it dealt. A record with a position in a
    # named pool is checkable; one without is just a tidy paragraph.
    return {"fields": fields, "rows": rows, "ids": ids, "of": n}


def _per_record(manifest: dict):
    """Attributes carried by ONE record, per record pool.

    Derived dimensions are excluded: a recode of an answer is not a second
    answer. PAGE_HIDDEN is excluded too, so the hero counts what the rest of
    the page can be seen to contain — with citizenship held back from display,
    the pool's own figure of 12 sat above a record card reading "the eleven
    values", and 11 is not inside "12-18". Understating the holdings by one
    costs nothing; a page arguing that its numbers survive checking cannot
    contradict itself three screens apart.
    """
    return [len([d for d in (x.get("dimensions") or [])
                 if not str(d).endswith("_group") and d not in PAGE_HIDDEN])
            for x in (manifest.get("sources") or []) if x.get("pool_size")]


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
            "variables": split_dims(dims)[0],
            "grouped": split_dims(dims)[1],
            # The actual category labels, not just how many there are. The page
            # used to print "Age … 8", which tells a reader nothing: 8 of what?
            # Showing the eight bands makes the count self-explanatory and turns
            # the depth/structure contrast into something visible rather than
            # asserted.
            "values": _pool_values(d, split_dims(dims)[0]),
            "pool_size": stats.get("pool_size"),
            "rows_read": stats.get("rows_read"),
            "rows_eligible": stats.get("rows_eligible"),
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
    # World age x sex, summed across every country, folded into the same bands
    # the deep pool uses. Age and sex are the two attributes known for every
    # adult on earth, so the page draws them at WORLD shares; drawing them at
    # one country's shares while labelling them as global coverage would be
    # the exact substitution this page exists to argue against.
    world_age: dict = {}
    world_sex = {"Male": 0, "Female": 0}
    for iso3, rec in sorted(countries.items(), key=lambda kv: -(kv[1].get("total") or 0)):
        ll = coords.get(iso3)
        if not ll:
            missing.append((iso3, rec.get("name")))
            continue
        lat, lon = ll
        for band in rec.get("age_sex") or []:
            label = WPP_TO_BAND.get(str(band.get("age") or ""))
            if not label:
                continue
            m, f = int(band.get("m") or 0), int(band.get("f") or 0)
            world_age[label] = world_age.get(label, 0) + m + f
            world_sex["Male"] += m
            world_sex["Female"] += f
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
        # Which countries the individual records are FROM. The page shows their
        # states and regions, so it has to be able to say whose; and naming
        # them from the pack means the sentence rewrites itself when a second
        # country lands, rather than staying "the United States" because
        # nobody remembered the copy was hardcoded.
        "deepNames": [r["n"] for r in rows if r["t"] == 2],
        # Computed here, not summed in the page: every other figure on that
        # page is generated from the pack, and one hand-rolled total would
        # silently stop tracking a change in the pack's age scope.
        "adultsRepresented": adults_total,
        # The page presents one population at two depths rather than two
        # datasets. These are the denominators for each: age and sex are known
        # for every adult, the other seven for the subset that has an
        # individual-record pool. They are NESTED — the deep figure is inside
        # the global one — so nothing on the page may add them.
        # What the pack actually HOLDS, across every pool, versus what those
        # holdings describe. The page leads with the first: a coverage figure
        # in the largest type on the page, above a records figure in the
        # colophon, ranks the two the flattering way round. Records are the
        # asset; coverage is what the asset is good for.
        "recordsHeld": sum(int(x.get("pool_size") or 0)
                           for x in (manifest.get("sources") or [])),
        # The UNION across pools, and the most any single record carries.
        # They differ — 19 vs 18 — and the difference matters: a page that
        # prints the union next to the words "per record" claims a record that
        # does not exist. No respondent answered both surveys.
        "attributesUnion": len({d for x in (manifest.get("sources") or [])
                                for d in (x.get("dimensions") or [])
                                if not str(d).endswith("_group")}),
        # A RANGE, because the pools differ and one number would misdescribe
        # whichever pool it did not come from. The Census records carry 12 and
        # the GSS records 18; printing the larger beside the total record count
        # claims 18 answers from ten million people who gave twelve.
        "attributesPerRecord": max(_per_record(manifest), default=0),
        "attributesPerRecordMin": min(_per_record(manifest), default=0),
        "poolCount": sum(1 for x in (manifest.get("sources") or [])
                         if x.get("pool_size")),
        "coversAll": adults_total,
        "coversDeep": us.get("population_represented"),
        # Age and sex at world shares, since those are the two the page claims
        # everywhere. The remaining seven stay at the deep pool's shares.
        # 400 whole records for the page's "deal a record" control. Seeded, so
        # a rebuild of an unchanged pack produces an unchanged atlas.
        "sampleRecords": _draw_sample("us", us.get("values") or {}, 400, 20260817),
        "worldValues": {
            "age": [{"v": v, "s": round(n / max(sum(world_age.values()), 1), 5)}
                    for v, n in sorted(world_age.items(),
                                       key=lambda kv: int(re.sub(r"\D", "", kv[0]) or 0))],
            "sex": [{"v": v, "s": round(n / max(sum(world_sex.values()), 1), 5)}
                    for v, n in world_sex.items()],
        },
        "structuralScope": "persons aged 20+ (UN 5-year bands)",
        "deepScope": (us.get("scope") or "persons aged 18+"),
        "structuralDims": ["age", "sex"],
        # deepDims is every FIELD in the pool; deepVars is the count of distinct
        # variables behind them, which is the figure comparable to the
        # structural layer's two. See split_dims for why they differ.
        "deepDims": us.get("dimensions") or [],
        # Category labels per variable, so the page can show the eight age
        # bands instead of the bare number 8.
        "deepValues": us.get("values") or {},
        "deepVars": us.get("variables") or [],
        "deepGrouped": us.get("grouped") or [],
        "deepPoolSize": us.get("pool_size"),
        "deepRowsRead": us.get("rows_read"),
        "deepRowsEligible": us.get("rows_eligible"),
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
