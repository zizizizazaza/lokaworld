"""Resolve a topic to the vendored population pack.

The pack is built offline by scripts/build_population_pack.py (global layer)
and scripts/build_pums_layer.py (US deep layer), and committed under
backend/data/population/. This module is the ONLY thing that reads it at
runtime: given the countries a world is about, it hands back a record pool the
population builder can sample whole people from.

Why a module here at all: without it the pack is a dead asset on disk. The
pipeline previously had exactly one source of demographics — marginals designed
by an LLM — and no way to tell an estimate from an observation downstream.

Design rules:
  - Read once, cache in-process. The pack is a few MB and never changes at
    runtime; re-reading it per run would be pure waste.
  - Resolve conservatively. A US record pool cannot represent a US+China
    public, so a multi-country topic falls back rather than quietly
    misrepresenting itself.
  - Always report what happened. `describe()` feeds the report's method box so
    a reader can see the vintage and the source behind every demographic.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

def _resolve_pack_dir() -> Path:
    """Locate the vendored pack across host, container and Render layouts.

    A single hardcoded relative path is not enough: docker-compose mounts
    ./backend/app over /app/backend/, so the module sits at
    /app/backend/services/... in the container but backend/app/services/... on
    the host — parents[2] means different things in each. Probe the candidates
    and pick the one that actually holds a MANIFEST; POPULATION_PACK_DIR
    overrides everything for deployments that put the data elsewhere.
    """
    env = os.getenv("POPULATION_PACK_DIR")
    if env:
        return Path(env)
    here = Path(__file__).resolve()
    candidates = [here.parents[2] / "data" / "population",   # host: backend/
                  here.parents[1] / "data" / "population",   # container mount
                  Path("/app/backend/data/population"),      # image layout
                  Path.cwd() / "data" / "population",
                  Path.cwd() / "backend" / "data" / "population"]
    for path in candidates:
        if (path / "MANIFEST.json").is_file():
            return path
    return candidates[0]


PACK_DIR = _resolve_pack_dir()

# Free-text country names (LLM output) → pack key. Deliberately small: a key
# only appears here once a deep layer for it has actually been built.
#
# Matched EXACTLY against the normalised form, never as a substring. Substring
# matching looks convenient but is a trap here: 'us' is inside 'russia', and
# 'america' is inside 'latin america' — either would silently anchor the wrong
# population. An unmatched name falls back, which is always the safe direction
# because the fallback is explicitly tagged as estimated.
_COUNTRY_ALIASES = {
    "us": ("united states", "united states of america", "the united states",
           "usa", "u s a", "u s", "us", "america", "united states us",
           # The demonym, because topics are written about people: "Would
           # Americans support…" names the country as surely as "US households"
           # does, and matching only the noun missed it.
           "american", "americans",
           "美国", "美利坚合众国", "美国人"),
}

# RLock, not Lock: _load_pool holds this while calling manifest()/_source_meta()
# to stamp provenance onto the pool, and manifest() takes the same lock on its
# first read. With a plain Lock that self-deadlocks — and it deadlocks only when
# a pool is loaded before the manifest has ever been read, which is exactly the
# production order (resolve() is the pipeline's first call into this module).
_lock = threading.RLock()
_manifest: Optional[Dict[str, Any]] = None
_pools: Dict[str, Optional[Dict[str, Any]]] = {}


def _norm(s: Any) -> str:
    return re.sub(r"[^a-z一-鿿]+", " ", str(s).strip().lower()).strip()


def _norm_bloc(s: Any) -> str:
    """Like _norm, but digits survive.

    _norm drops them, which is right for country names and wrong for blocs: it
    collapses "ASEAN-5" onto "ASEAN", and since the two are different
    populations (5 members, ~370m adults vs 10 members, ~470m) the later key
    silently overwrote the earlier one in the alias index. Adding ASEAN-5 broke
    ASEAN until this existed. Same hazard for EU27 / EA20 / G7.
    """
    return re.sub(r"[^a-z0-9一-鿿]+", " ", str(s).strip().lower()).strip()


# Reader-facing names for the sources. source_id is an internal key that
# encodes the vintage and, for the UN layer, the country too
# ("un_wpp_2024:ARE"), and printing it raw put the year in a report sentence
# twice — "drawn from UN WPP 2024 UAE data (2024 vintage, persons aged 20+)".
# The vintage stays in the structured record (`reference_year`) and in the fact
# sheet; it is only the prose that names the survey and stops there.
_SOURCE_LABELS = {
    "un_wpp_2024": "UN WPP",
    "us_pums_2023_1yr": "US PUMS",
    "us_gss_2018_2024": "US GSS",
    "worldbank_wdi": "World Bank WDI",
}


def source_label(source_id: Optional[str]) -> Optional[str]:
    """Short reader-facing name for a source_id, vintage and scope stripped.

    Falls back to deriving one so a source added to the pack tomorrow reads
    sensibly without an entry here: drop the country suffix, drop version and
    year tokens, upper-case what remains.
    """
    if not source_id or not str(source_id).strip():
        return None
    base = str(source_id).strip().split(":", 1)[0]
    if base in _SOURCE_LABELS:
        return _SOURCE_LABELS[base]
    parts = [p for p in re.split(r"[_\-]", base)
             if p and not re.fullmatch(r"\d{4}|\d+yr|v\d+", p)]
    return " ".join(p.upper() if len(p) <= 5 else p.capitalize()
                    for p in parts) or base


def manifest() -> Dict[str, Any]:
    """The pack's provenance record. Empty dict when no pack is installed."""
    global _manifest
    if _manifest is None:
        with _lock:
            if _manifest is None:
                path = PACK_DIR / "MANIFEST.json"
                try:
                    _manifest = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError) as e:
                    logger.info(f"population pack: no usable MANIFEST ({e})")
                    _manifest = {}
    return _manifest


def _source_meta(source_id: str) -> Dict[str, Any]:
    for s in manifest().get("sources", []):
        if s.get("id") == source_id:
            return s
    return {}


def _load_columns(pool: Dict[str, Any], base: Path, n: int) -> int:
    """Read a packed_v2 pool's column files into pool['column_data'].

    Returns the usable record count: the SHORTEST column, not the declared `n`.
    A column that failed to write leaves the pool describing more people than
    it holds, and every read past the end would then be a silent IndexError on
    a background thread. Truncating to the shortest keeps every row complete.
    """
    data: Dict[str, str] = {}
    dims: List[str] = list(pool.get("dims") or [])
    for dim in dims:
        rel = (pool.get("columns") or {}).get(dim) or f"col/{dim}.col"
        try:
            data[dim] = (base / rel).read_text(encoding="ascii").strip()
        except (OSError, ValueError) as e:
            logger.warning(f"population pack: column '{dim}' unreadable ({e})")
            return 0
    pool["column_data"] = data
    have = min((len(v) for v in data.values()), default=0)
    if have < n:
        logger.warning(f"population pack: declared {n:,} records but the "
                       f"shortest column holds {have:,}; using {have:,}")
        pool["n"] = have
    return have


def _load_pool(key: str) -> Optional[Dict[str, Any]]:
    """Load and cache one country's record pool (e.g. us/sample.json)."""
    if key in _pools:
        return _pools[key]
    with _lock:
        if key in _pools:
            return _pools[key]
        path = PACK_DIR / key / "sample.json"
        pool: Optional[Dict[str, Any]] = None
        try:
            pool = json.loads(path.read_text(encoding="utf-8"))
            # `n` for a packed pool, record list for the verbose one.
            n = int(pool.get("n") or len(pool.get("records") or []))
            if pool.get("format") == "packed_v2":
                n = _load_columns(pool, path.parent, n)
            if not n or not pool.get("dims"):
                logger.warning(f"population pack: {path.name} has no usable records")
                pool = None
            else:
                _add_coarse_dims(pool)
                meta = _source_meta(pool.get("source_id", ""))
                pool["pack_version"] = manifest().get("pack_version")
                pool["reference_year"] = meta.get("reference_year")
                pool["scope"] = meta.get("scope")
                pool["license"] = meta.get("license")
                logger.info(f"population pack: loaded {key} — {n:,} records "
                            f"from {pool.get('source_id')} "
                            f"({meta.get('reference_year')})")
        except FileNotFoundError:
            logger.info(f"population pack: no deep layer for '{key}'")
        except (OSError, json.JSONDecodeError) as e:
            logger.warning(f"population pack: failed to load {key} ({e})")
        _pools[key] = pool
        return pool


_ALIAS_TO_KEY = {a: k for k, aliases in _COUNTRY_ALIASES.items() for a in aliases}

# Coarse REPORTING groups derived from the fine-grained source categories.
#
# Why: a subgroup figure needs roughly 30 agents behind it to be worth quoting,
# so the number of categories on a reported axis is bounded by the agent
# budget. Splitting income eight ways spreads ~190 public agents into cells of
# ~24 — every one of them unquotable. Four ways puts ~48 in each.
#
# Coarsening beats buying more agents here: thinness comes from having many
# small categories, and no realistic budget rescues a 0.2%-of-population
# category (Pacific Islander would need ~14,000 public agents proportionally).
#
# The fine dimension is KEPT. It still goes into the persona prompt, so agents
# act as someone in a specific income band; only the reporting/stratification
# axis is coarse. Groups follow conventional distributional-analysis cuts, and
# are NOT tuned to make the reportable flag turn green — a group that is still
# too thin should be reported as such.
_COARSE_MAPS: Dict[str, Any] = {
    "income": ("income_group", {
        "No income / loss": "Low", "<$15k": "Low",
        "$15k-35k": "Lower-middle",
        "$35k-50k": "Middle", "$50k-75k": "Middle",
        "$75k-100k": "Upper", "$100k-150k": "Upper", "$150k+": "Upper",
    }),
    "education": ("education_group", {
        "Less than high school": "High school or less",
        "High school": "High school or less",
        "Some college": "Some college", "Associate": "Some college",
        "Bachelor": "Bachelor", "Graduate": "Graduate",
    }),
    "ethnicity": ("ethnicity_group", {
        "White (non-Hispanic)": "White (non-Hispanic)",
        "Hispanic": "Hispanic",
        "Black (non-Hispanic)": "Black (non-Hispanic)",
    }),   # everything else → "Other"
    "employment": ("employment_group", {
        "Employed": "Employed", "Armed forces": "Employed",
        "Unemployed": "Unemployed",
        "Not in labor force": "Not in labor force",
    }),
    "age": ("age_group", {
        "18-24": "18-34", "25-34": "18-34",
        "35-44": "35-54", "45-54": "35-54",
        "55-64": "55-64",
        "65-74": "65+", "75-84": "65+", "85+": "65+",
    }),
}


# Must match scripts/build_pums_layer.py — the packed pool's cell encoding.
_ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
_NULL_CHAR = "-"


def _derive_coarse_columns(pool: Dict[str, Any]) -> None:
    """Add each coarse reporting group as a translated copy of its source
    column. Appends to dims/codes/column_data in step, so column i of `codes`
    keeps describing dimension i of `dims` — the contract _build_sampler and
    _cell both read positionally."""
    dims: List[str] = pool.get("dims") or []
    codes: List[List[str]] = pool.get("codes") or []
    data: Dict[str, str] = pool.get("column_data") or {}
    added: List[str] = []
    for src, (new_dim, mapping) in _COARSE_MAPS.items():
        if src not in dims or new_dim in dims or src not in data:
            continue
        src_codes = codes[dims.index(src)]
        new_codes: List[str] = []
        table: Dict[int, str] = {}
        for i, value in enumerate(src_codes):
            # An unmapped category becomes 'Other' rather than vanishing: it
            # must stay in the denominator, visible, not silently dropped.
            grouped = mapping.get(value, "Other")
            if grouped not in new_codes:
                new_codes.append(grouped)
            table[ord(_ALPHABET[i])] = _ALPHABET[new_codes.index(grouped)]
        table[ord(_NULL_CHAR)] = _NULL_CHAR      # missing stays missing
        data[new_dim] = data[src].translate(table)
        dims.append(new_dim)
        codes.append(new_codes)
        added.append(new_dim)
    pool["coarse_dims"] = added


def _add_coarse_dims(pool: Dict[str, Any]) -> None:
    """Append derived reporting groups to the pool, in place.

    Values are appended positionally to each record, so `dims` order stays the
    contract _build_sampler reads. A source value absent from a map falls back
    to 'Other' rather than being dropped — an unmapped category must stay
    visible, not silently vanish from the denominator.
    """
    # A packed_v1 pool ships its coarse groups already derived (see
    # scripts/build_pums_layer.py) — rewriting a row-major code string at every
    # start-up would be pure waste.
    if pool.get("format") == "packed_v1":
        pool["coarse_dims"] = [d for d in (pool.get("dims") or [])
                               if any(d == nd for _s, (nd, _m) in _COARSE_MAPS.items())]
        return

    # packed_v2 stores one string per column, so a coarse group is one
    # str.translate() over its source column — a single C-level pass, fast
    # enough (tens of ms over ten million cells) that shipping the derived
    # columns on disk would cost 10 MB apiece to save nothing.
    if pool.get("format") == "packed_v2":
        _derive_coarse_columns(pool)
        return
    dims: List[str] = pool.get("dims") or []
    added: List[str] = []
    for src, (new_dim, mapping) in _COARSE_MAPS.items():
        if src not in dims or new_dim in dims:
            continue
        col = dims.index(src)
        for rec in pool.get("records") or []:
            values = rec.get("v")
            if not isinstance(values, list):
                continue
            raw = values[col] if col < len(values) else None
            values.append(mapping.get(raw, "Other") if raw is not None else None)
        dims.append(new_dim)
        added.append(new_dim)
    if added:
        pool["dims"] = dims
        pool["coarse_dims"] = added
        logger.info(f"population pack: derived reporting groups {added}")


# --- Tier B: structural layer for every country the UN publishes -------------
#
# Only a handful of countries release individual-level microdata that may be
# redistributed (the US ACS PUMS is essentially it), so a record pool with a
# full joint distribution cannot exist for most of the world. What DOES exist
# for 237 countries is a real age x sex cross-tab. Anchoring those dimensions
# to observed counts — and labelling every other dimension as estimated — beats
# inventing all of them, and it is honest about which is which.

# The UN uses formal names ('Russian Federation'); models write common ones.
_UN_NAME_ALIASES = {
    "united states": "USA", "usa": "USA", "us": "USA", "america": "USA",
    "united kingdom": "GBR", "uk": "GBR", "britain": "GBR",
    "great britain": "GBR", "england": "GBR",
    "south korea": "KOR", "korea": "KOR", "north korea": "PRK",
    "russia": "RUS", "iran": "IRN", "vietnam": "VNM", "viet nam": "VNM",
    "turkey": "TUR", "turkiye": "TUR", "syria": "SYR", "laos": "LAO",
    "bolivia": "BOL", "venezuela": "VEN", "tanzania": "TZA",
    "moldova": "MDA", "macedonia": "MKD", "czech republic": "CZE",
    "ivory coast": "CIV", "taiwan": "TWN", "hong kong": "HKG",
    "uae": "ARE", "united arab emirates": "ARE", "drc": "COD",
    "中国": "CHN", "日本": "JPN", "德国": "DEU", "英国": "GBR",
    "法国": "FRA", "印度": "IND", "俄罗斯": "RUS", "韩国": "KOR",
    "巴西": "BRA", "美国": "USA",
}

# WPP publishes 5-year bands; fold them into the labels the deep layer uses so
# age parsing and the coarse groups work unchanged. Starts at 20 because that
# is where a WPP band begins — the deep layer's 18+ cut has no equivalent here,
# so each tier states its own scope instead of pretending they match.
_WPP_AGE_MAP = {
    "20-24": "18-24", "25-29": "25-34", "30-34": "25-34",
    "35-39": "35-44", "40-44": "35-44", "45-49": "45-54", "50-54": "45-54",
    "55-59": "55-64", "60-64": "55-64", "65-69": "65-74", "70-74": "65-74",
    "75-79": "75-84", "80-84": "75-84", "85-89": "85+", "90-94": "85+",
    "95-99": "85+", "100+": "85+",
}

_global: Optional[Dict[str, Any]] = None
_indicators: Optional[Dict[str, Any]] = None
_name_index: Optional[Dict[str, str]] = None
_structural: Dict[str, Optional[Dict[str, Any]]] = {}


def _load_json(rel: str, default: Any) -> Any:
    try:
        return json.loads((PACK_DIR / rel).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        logger.info(f"population pack: {rel} unavailable ({e})")
        return default


def _load_global() -> Dict[str, Any]:
    global _global
    if _global is None:
        with _lock:
            if _global is None:
                _global = _load_json("_global/age_sex_by_country.json",
                                     {"countries": {}})
    return _global


def _load_indicators() -> Dict[str, Any]:
    global _indicators
    if _indicators is None:
        with _lock:
            if _indicators is None:
                _indicators = _load_json("_global/country_indicators.json",
                                         {"countries": {}})
    return _indicators


def _iso3_for(name: str) -> Optional[str]:
    """Free-text country name → ISO3, via the UN's own names plus aliases."""
    global _name_index
    if _name_index is None:
        with _lock:
            if _name_index is None:
                idx = dict(_UN_NAME_ALIASES)
                for iso, entry in (_load_global().get("countries") or {}).items():
                    idx.setdefault(_norm(entry.get("name") or ""), iso)
                    idx.setdefault(_norm(iso), iso)
                _name_index = idx
    return _name_index.get(_norm(name))


def _structural_pool(iso3: str) -> Optional[Dict[str, Any]]:
    """Weighted age x sex pool for one country, from observed UN counts.

    One record per (age band, sex) cell carrying that cell's real population as
    its weight, so a weight-proportional draw reproduces the country's true age
    and sex structure — and their joint, the source being a cross-tab rather
    than two independent marginals.
    """
    if iso3 in _structural:
        return _structural[iso3]
    with _lock:
        entry = (_load_global().get("countries") or {}).get(iso3)
        pool = None
        if entry:
            cells: Dict[Any, float] = {}
            for band in entry.get("age_sex") or []:
                label = _WPP_AGE_MAP.get(str(band.get("age")))
                if not label:
                    continue                    # under-20: not simulated
                for key, sex in (("m", "Male"), ("f", "Female")):
                    try:
                        n = float(band.get(key) or 0)
                    except (TypeError, ValueError):
                        n = 0.0
                    if n > 0:
                        cells[(label, sex)] = cells.get((label, sex), 0.0) + n
            if cells:
                pool = {
                    "source_id": f"un_wpp_2024:{iso3}",
                    "_needs_coarse": True,
                    "tier": "structural",
                    "dims": ["age", "sex"],
                    "records": [{"w": w, "v": [a, s]}
                                for (a, s), w in cells.items()],
                    "country": entry.get("name"),
                    "reference_year": _load_global().get("reference_year"),
                    "adults_represented": int(sum(cells.values())),
                    "scope": "persons aged 20+ (UN 5-year bands)",
                    "license": "UN Population Division — open, attribution required",
                    "indicators": (_load_indicators().get("countries") or {}
                                   ).get(iso3) or {},
                }
                # Derive the coarse reporting groups here too — without them
                # the ONLY observed dimension (age) never reaches the report's
                # evidence table, which then showed nothing but estimates.
                pool.pop("_needs_coarse", None)
                _add_coarse_dims(pool)
                logger.info(f"population pack: structural layer for {iso3} "
                            f"({entry.get('name')}) — "
                            f"{pool['adults_represented']:,} adults, "
                            f"age x sex observed, dims={pool['dims']}")
        _structural[iso3] = pool
        return pool


# --- Tier C: supranational blocs ---------------------------------------------
# A topic can name a real, well-defined population that is not a country. The
# world model reaches for these on purpose: asked to build a world for "a
# REGIONAL energy price spike", it answered `["Euro Area"]` and populated it
# with the ECB, Eurostat and the European Commission — a correct, coherent
# reading. Tiers A and B then both missed, because "Euro Area" has no ISO3, and
# a topic with a perfectly well-defined 350-million-person population fell back
# to LLM_ESTIMATED with zero observed dimensions.
#
# Membership is hardcoded, and that is the right shape HERE even though a
# hardcoded institution -> country table was rejected earlier. The two differ in
# kind: institution names are an open set the world model invents fresh every
# run, so a table misses exactly the cases it was added for. Bloc membership is
# a closed, factual, slow-moving list — and it must be exactly right, because a
# wrong member silently corrupts the aggregate. Asking a model whether Croatia
# is in the euro area (it is, since 2023) invites a confident wrong answer that
# nothing downstream would catch.
_BLOCS: Dict[str, Dict[str, Any]] = {
    "euro area": {
        "name": "Euro Area",
        "aliases": ("eurozone", "euro zone", "euro-area", "ea20", "emu"),
        # 20 members as of 2023 (Croatia joined 2023-01-01).
        "members": ("AUT", "BEL", "HRV", "CYP", "EST", "FIN", "FRA", "DEU",
                    "GRC", "IRL", "ITA", "LVA", "LTU", "LUX", "MLT", "NLD",
                    "PRT", "SVK", "SVN", "ESP"),
    },
    "european union": {
        "name": "European Union",
        "aliases": ("eu", "eu27", "eu-27"),
        "members": ("AUT", "BEL", "BGR", "HRV", "CYP", "CZE", "DNK", "EST",
                    "FIN", "FRA", "DEU", "GRC", "HUN", "IRL", "ITA", "LVA",
                    "LTU", "LUX", "MLT", "NLD", "POL", "PRT", "ROU", "SVK",
                    "SVN", "ESP", "SWE"),
    },
    "asean": {
        "name": "ASEAN",
        "aliases": ("association of southeast asian nations", "asean-10"),
        "members": ("BRN", "KHM", "IDN", "LAO", "MYS", "MMR", "PHL", "SGP",
                    "THA", "VNM"),
    },
    "asean-5": {
        # The IMF's standing five, and a different population from ASEAN-10 —
        # ~470m adults vs ~370m. A topic that says ASEAN-5 means these five.
        "name": "ASEAN-5",
        "aliases": ("asean5", "asean 5"),
        "members": ("IDN", "MYS", "PHL", "SGP", "THA"),
    },
    "nordics": {
        "name": "Nordic countries",
        "aliases": ("nordic", "nordic countries", "nordic region",
                    "scandinavia", "scandinavian countries"),
        "members": ("DNK", "FIN", "ISL", "NOR", "SWE"),
    },
    "gcc": {
        "name": "Gulf Cooperation Council",
        "aliases": ("gulf cooperation council", "gulf states", "gcc countries"),
        "members": ("BHR", "KWT", "OMN", "QAT", "SAU", "ARE"),
    },
    "mercosur": {
        "name": "Mercosur",
        "aliases": ("mercosul",),
        "members": ("ARG", "BRA", "PRY", "URY", "BOL"),
    },
}
_BLOC_ALIAS: Dict[str, str] = {}
for _k, _b in _BLOCS.items():
    _BLOC_ALIAS[_norm_bloc(_k)] = _k
    _BLOC_ALIAS[_norm_bloc(_b["name"])] = _k
    for _a in _b["aliases"]:
        _BLOC_ALIAS[_norm_bloc(_a)] = _k


def _bloc_key(*candidates: Any) -> Optional[str]:
    """First candidate string that names a bloc."""
    for raw in candidates:
        if raw is None:
            continue
        key = _BLOC_ALIAS.get(_norm_bloc(raw))
        if key:
            return key
    return None

_bloc_cache: Dict[str, Optional[Dict[str, Any]]] = {}


def _bloc_pool(key: str) -> Optional[Dict[str, Any]]:
    """Age x sex for a bloc, summed cell-by-cell over its members.

    Summing the raw counts — not averaging the members' shares — is what makes
    this the bloc's real age structure: Germany carries ~154x Malta's weight
    because it has ~154x the adults, exactly as it does in the bloc itself.
    Averaging the 20 members' shares would instead give Malta and Germany an
    equal vote and describe a country that does not exist.

    A member the UN pack lacks is dropped and NAMED in `scope`, never silently
    skipped: an aggregate quietly missing France is not the euro area, and the
    report has no other way to know.
    """
    if key in _bloc_cache:
        return _bloc_cache[key]
    with _lock:
        bloc = _BLOCS.get(key)
        pool = None
        if bloc:
            countries = _load_global().get("countries") or {}
            cells: Dict[Any, float] = {}
            covered, missing = [], []
            for iso3 in bloc["members"]:
                entry = countries.get(iso3)
                if not entry:
                    missing.append(iso3)
                    continue
                covered.append(iso3)
                for band in entry.get("age_sex") or []:
                    label = _WPP_AGE_MAP.get(str(band.get("age")))
                    if not label:
                        continue                # under-20: not simulated
                    for k, sex in (("m", "Male"), ("f", "Female")):
                        try:
                            n = float(band.get(k) or 0)
                        except (TypeError, ValueError):
                            n = 0.0
                        if n > 0:
                            cells[(label, sex)] = cells.get((label, sex), 0.0) + n
            if cells and covered:
                scope = (f"persons aged 20+ (UN 5-year bands), summed over "
                         f"{len(covered)} of {len(bloc['members'])} member "
                         f"states")
                if missing:
                    scope += f"; NOT covered: {', '.join(missing)}"
                pool = {
                    "source_id": f"un_wpp_2024:{key.replace(' ', '_')}",
                    "tier": "structural",
                    "dims": ["age", "sex"],
                    "records": [{"w": w, "v": [a, s]}
                                for (a, s), w in cells.items()],
                    "country": bloc["name"],
                    "bloc_members": covered,
                    "reference_year": _load_global().get("reference_year"),
                    "adults_represented": int(sum(cells.values())),
                    "scope": scope,
                    "license": "UN Population Division — open, attribution required",
                }
                _add_coarse_dims(pool)
                logger.info(
                    f"population pack: bloc layer for {bloc['name']} — "
                    f"{pool['adults_represented']:,} adults across "
                    f"{len(covered)} members, age x sex observed"
                    + (f"; missing {missing}" if missing else ""))
        _bloc_cache[key] = pool
        return pool


def _identities(countries: Optional[List[Any]]) -> List[str]:
    """Distinct countries the topic is about.

    A country we have no pack for still counts as its own identity — that is
    the whole point. A US+China topic must resolve to TWO identities so it
    falls back, rather than one because only 'us' happens to have a pack.
    """
    seen: List[str] = []
    for raw in (countries or []):
        n = _norm(raw)
        if not n or n in ("global", "worldwide", "world", "international"):
            continue
        ident = _ALIAS_TO_KEY.get(n, n)
        if ident not in seen:
            seen.append(ident)
    return seen


def scope_from_labels(labels: Optional[List[Any]]) -> Optional[str]:
    """The place named inside free-text population labels, or None.

    `countries` answers "which countries does this system involve", but the pool
    has to answer "whose population is being simulated", and for any topic where
    a foreign actor causes a domestic effect those differ. A shipped run on "the
    Fed cuts 50bp — trace the impact on ASEAN-5" listed six countries (the US
    plus the five), so `resolve()` saw a multi-country topic and fell back to
    estimated. Its world contained exactly one public node: "ASEAN-5
    Households". The US was there because the Fed is the shock, not because
    American households were being simulated.

    A public node names its own scope, and it is the more authoritative signal
    of the two — by definition it IS the simulated population. Matching is on
    whole words so "US" cannot fire inside "Business", and longest-first so
    "ASEAN-5 Households" resolves to ASEAN-5 rather than ASEAN.
    """
    texts = [_norm_bloc(x) for x in (labels or []) if str(x or "").strip()]
    if not texts:
        return None

    index: List[Any] = []
    for alias, key in _BLOC_ALIAS.items():
        index.append((alias, _BLOCS[key]["name"]))
    for alias, key in _ALIAS_TO_KEY.items():
        index.append((_norm_bloc(alias), key))
    for entry in (_load_global().get("countries") or {}).values():
        name = entry.get("name") or ""
        if name:
            index.append((_norm_bloc(name), name))
    # Longest alias first: "asean 5" must beat "asean", and a two-letter code
    # must never pre-empt a full name.
    index.sort(key=lambda p: len(p[0]), reverse=True)

    hits: List[Optional[str]] = []
    for text in texts:
        hit = None
        for alias, out in index:
            if len(alias) < 2:
                continue
            if re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", text):
                hit = out
                break                      # one place per label
        hits.append(hit)

    named = {h for h in hits if h}
    if len(named) != 1:
        return None                        # several places, or none
    # One label naming a place while another names none is ambiguous, not a
    # match: a world holding "US Households" and "Chinese Households" would
    # otherwise anchor the whole public to the US, which is the exact
    # misrepresentation the multi-country fallback exists to prevent. Demonyms
    # ("Chinese") are not in the index, so silence there is not evidence.
    if any(h is None for h in hits):
        return None
    return next(iter(named))


def locatable_country(countries: Optional[List[Any]]) -> Optional[str]:
    """The one real country this topic names, or None.

    "Real" means it maps to an actual place — a pack alias or a UN country.
    A placeholder like "Regional (Generic)" is a string, not a location, and
    callers that put a country into a prompt need to tell the two apart:
    "fit this country's real population" is a coherent instruction for Germany
    and an incoherent one for "Regional (Generic)", which is how a country-less
    run ended up with US Census divisions in its demographics.
    """
    idents = _identities(countries)
    if len(idents) != 1:
        return None
    key = idents[0]
    if key in _COUNTRY_ALIASES:
        return key
    # A bloc is a real place with its own regions, so the marginals prompt may
    # name them ("euro area regions") rather than being pushed to neutral strata.
    bloc_key = _bloc_key(*(countries or []), key)
    if bloc_key:
        return _BLOCS[bloc_key]["name"]
    iso3 = _iso3_for(key if len(key) == 3 else str(idents[0]))
    if not iso3:
        for raw in (countries or []):
            iso3 = _iso3_for(str(raw))
            if iso3:
                break
    if not iso3:
        return None
    entry = (_load_global().get("countries") or {}).get(iso3) or {}
    return entry.get("name") or iso3


def country_count(countries: Optional[List[Any]]) -> int:
    """How many distinct countries this topic names.

    Callers use it to tell the two `resolve() -> None` cases apart. 0 or 1 means
    "nothing usable named" and a better country may be worth inferring; 2+ means
    the topic deliberately spans countries and a single-country pool would
    misrepresent it — that fallback must not be second-guessed.
    """
    return len(_identities(countries))


# Country key → attitude pool, where a survey exists that asked the SAME people
# both the demographic and the attitude questions. Only the US so far: GSS is
# public with no commercial restriction, while the cross-national equivalents
# (WVS, the regional barometers) are either unreachable from here or carry
# terms we have not cleared.
_ATTITUDE_POOLS = {"us": "us_gss"}

# A topic needs the attitude pool when its outcome IS an opinion. The census
# layer cannot answer these at any sample size — it holds no belief, trust or
# partisanship column — so the trade (fewer unique respondents, no extra
# geography) is worth taking whenever one of these is the question.
_ATTITUDE_WORDS = (
    "support", "oppose", "opposition", "approval", "disapprove", "backlash",
    "sentiment", "opinion", "poll", "polling", "vote", "voter", "voting",
    "election", "referendum", "turnout", "midterm", "ballot", "candidate",
    "campaign", "primary election", "trust", "distrust", "confidence in",
    "perception", "perceive", "attitude", "believe", "belief", "willingness",
    "acceptance", "resistance", "protest", "boycott", "outrage", "partisan",
    "political", "ideology", "satisfaction", "happiness", "wellbeing",
    "民意", "支持率", "反对", "信任", "态度", "舆情", "选举", "投票",
)


def needs_attitudes(text: Any) -> bool:
    """Whether the topic's outcome is an opinion rather than a magnitude."""
    if not text:
        return False
    low = str(text).lower()
    return any(w in low for w in _ATTITUDE_WORDS)


def resolve(countries: Optional[List[Any]],
            topic: Any = None) -> Optional[Dict[str, Any]]:
    """Return the record pool for this topic, or None to fall back.

    `topic` is any free text describing the question (requirement, summary,
    poll wording). When it reads as an opinion question and the country has an
    attitude pool, that pool wins: the demographic pool has more records but no
    column that could answer it.

    None means "no pack covers this" — the caller must then use LLM marginals
    AND mark the result estimated. Returning a mismatched pool would be worse
    than falling back, because it would look grounded while being wrong.
    """
    idents = _identities(countries)
    if not idents:
        return None
    if len(idents) > 1:
        # e.g. a US+China trade topic: one country's population cannot describe
        # the combined public, so anchoring to it would misrepresent.
        logger.info(f"population pack: topic spans {idents} — no single-country "
                    f"pool applies, falling back to marginals")
        return None
    key = idents[0]

    # Tier A — real individual records, full joint distribution. An attitude
    # pool for the same country is preferred when the question calls for one.
    if key in _COUNTRY_ALIASES:
        att = _ATTITUDE_POOLS.get(key)
        if att and needs_attitudes(topic):
            pool = _load_pool(att)
            if pool:
                logger.info(f"population pack: attitude topic — using {att} "
                            f"instead of the demographic pool for '{key}'")
                return pool
            logger.info(f"population pack: attitude topic but no {att} pool "
                        f"installed; falling back to the demographic pool")
        pool = _load_pool(key)
        if pool:
            return pool
    # Tier C — a named bloc IS one well-defined population, so it is checked
    # before the ISO3 lookup that cannot represent it. Placed here rather than
    # last because "European Union" must not first half-match some country.
    # Match on the RAW strings first: _identities normalises through _norm,
    # which has already eaten the digit that separates ASEAN-5 from ASEAN.
    bloc_key = _bloc_key(*(countries or []), key)
    if bloc_key:
        pool = _bloc_pool(bloc_key)
        if pool:
            return pool
    # Tier B — observed age x sex for any country the UN publishes. Partial:
    # everything else still comes from estimated marginals, and `describe`
    # says which is which so the report can too.
    iso3 = _iso3_for(key if len(key) == 3 else str(idents[0]))
    if not iso3:
        for raw in (countries or []):
            iso3 = _iso3_for(str(raw))
            if iso3:
                break
    if iso3:
        return _structural_pool(iso3)
    logger.info(f"population pack: no layer for '{key}'")
    return None


# Dimensions worth splitting a public on, in the order a reader would expect
# them. Excludes the derived `_group` recodes (the fine band is what a node name
# should quote) and dimensions too sparse or too incidental to define a group.
_SPLITTABLE = ("income", "age", "education", "region", "employment",
               "ethnicity", "party_id", "political_view",
               "confidence_government", "social_trust", "religion",
               "financial_satisfaction", "happiness", "marital_status")


def countries_in_text(text: Any) -> List[str]:
    """Countries named in free text, for callers that have no country field.

    A last resort, not a replacement for the world's own `countries`: it only
    recognises names the pack already knows, and returns them in the order they
    appear so a single-country topic still resolves to one identity.
    """
    if not text:
        return []
    low = f" {_norm(text)} "
    # Phrases that contain a country alias but name something else. Removed
    # before matching, because word boundaries alone do not help here: "latin
    # america" ends in the whole token "america".
    for decoy in ("latin america", "south america", "central america",
                  "north america", "americas"):
        low = low.replace(f" {decoy} ", " ")
    found: List[str] = []
    for alias, key in _ALIAS_TO_KEY.items():
        # Whole-token match, so short aliases stay usable: dropping anything
        # under three characters to keep 'us' out of 'russia' also dropped the
        # only alias most US topics actually use, and nothing resolved.
        if re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", low) \
                and key not in found:
            found.append(key)
    for iso, entry in (_load_global().get("countries") or {}).items():
        name = _norm(entry.get("name") or "")
        if len(name) > 3 and f" {name} " in low and iso not in found:
            found.append(iso)
    return found


def dimension_values(pool: Optional[Dict[str, Any]],
                     dim: str) -> List[str]:
    """The values a dimension actually takes in this pool."""
    if not pool or dim not in (pool.get("dims") or []):
        return []
    col = pool["dims"].index(dim)
    if str(pool.get("format") or "").startswith("packed_"):
        codes = pool.get("codes") or []
        return list(codes[col]) if col < len(codes) else []
    seen: List[str] = []
    for rec in pool.get("records") or []:
        values = rec.get("v") or []
        v = values[col] if col < len(values) else None
        if v is not None and v not in seen:
            seen.append(str(v))
    return seen


def splittable_vocabulary(pool: Optional[Dict[str, Any]]) -> str:
    """The pool's own dimensions and values, rendered for the world prompt.

    The world model decides how to divide the public, and a node name is what
    later constrains who gets drawn into it — but only if the name refers to an
    attribute this pool actually holds, spelled the way the pool spells it. Left
    to invent, a model writes "Households below 80% AMI" or "Sceptical
    households": reasonable English, no matching column, so the node silently
    draws from the whole population and the split is decorative.

    Handing it the real vocabulary removes both failure modes at once — it
    cannot name a dimension we do not have, and it cannot spell one we do have
    differently. Regenerated per pool, so a different country or an attitude
    pool automatically offers a different menu.
    """
    if not pool:
        return ""
    lines: List[str] = []
    for dim in _SPLITTABLE:
        values = dimension_values(pool, dim)
        if len(values) < 2:
            continue
        lines.append(f"  {dim}: " + " | ".join(values))
    if not lines:
        return ""
    return ("The population data available for this topic can be split on these "
            "attributes ONLY, using these exact value labels:\n"
            + "\n".join(lines))


def unconstrained_labels(pool: Optional[Dict[str, Any]],
                         labels: Optional[List[Any]]) -> List[str]:
    """Public node names that match no value in the pool.

    A name that matches nothing does not narrow the draw, so the node is a
    label over a random slice of the whole population. That is not visible
    anywhere downstream unless something says so — hence this check, and the
    warning the caller logs from it.
    """
    if not pool or not labels:
        return []
    # Compare on a form that keeps digits and currency, and collapses only
    # spacing: _norm strips '$' and every digit, which turns "$15k-35k" into
    # "k k" and made a correctly-named node look unmatched — while leaving
    # "below 80% AMI" matchable against the value "Low" on a substring test.
    def key(s: Any) -> str:
        return re.sub(r"[^a-z0-9$%<+-]+", " ", str(s).lower()).strip()

    vocab = [key(v) for dim in _SPLITTABLE for v in dimension_values(pool, dim)]
    vocab = [v for v in vocab if len(v) > 2]
    if not vocab:
        return []
    out = []
    for raw in labels:
        k = f" {key(raw)} "
        # Word-boundary containment, not bare substring: 'low' must not be
        # found inside 'below', which is exactly how "below 80% AMI" passed.
        if not any(f" {v} " in k or k.find(f" {v} ") >= 0 or
                   re.search(rf"(?<![a-z0-9]){re.escape(v)}(?![a-z0-9])", k)
                   for v in vocab):
            out.append(str(raw))
    return out


def describe(pool: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """One-line provenance for the report's method box / run metadata."""
    if not pool:
        return {"anchored": False, "tier": "estimated",
                "source": "LLM_ESTIMATED",
                "observed_dimensions": [],
                "note": "No population data covered this topic; every "
                        "demographic distribution was estimated by the model "
                        "and is not traceable to a statistical source."}
    tier = pool.get("tier") or "deep"
    out = {
        "anchored": True,
        "tier": tier,
        "source_id": pool.get("source_id"),
        # What the report prints. source_id stays for machine consumers and
        # for the audit trail; prose gets the survey's name without a vintage.
        "source_label": source_label(pool.get("source_id")),
        "reference_year": pool.get("reference_year"),
        "pack_version": pool.get("pack_version"),
        "records": int(pool.get("n") or len(pool.get("records") or [])),
        # ONLY these are observed. Any other dimension on a persona came from
        # estimated marginals — stating it per-dimension stops a partially
        # anchored population from being presented as a fully sourced one.
        "observed_dimensions": [d for d in (pool.get("dims") or [])
                                if not d.endswith("_group")],
        "scope": pool.get("scope"),
        "license": pool.get("license"),
    }
    if tier == "structural":
        out.update({
            "country": pool.get("country"),
            "adults_represented": pool.get("adults_represented"),
            "country_indicators": pool.get("indicators"),
            "note": "Age and sex are observed from UN population data; all "
                    "other demographic dimensions are model-estimated. Do not "
                    "present income, education or employment splits for this "
                    "country as statistically sourced.",
        })
        members = pool.get("bloc_members")
        if members:
            # The bloc's age x sex is real, but it is an AGGREGATE: it describes
            # the union, not any member. A finding read back as "Germans are
            # older" would be unsupported by this pool even though the pool is
            # observed data, so the distinction has to reach the report.
            out.update({
                "bloc_members": members,
                "member_count": len(members),
                "note": (f"Age and sex are observed from UN population data, "
                         f"summed across the {len(members)} member states of "
                         f"{pool.get('country')}; all other demographic "
                         f"dimensions are model-estimated. The distribution "
                         f"describes the bloc as a whole — it cannot support "
                         f"any finding about an individual member state, and "
                         f"income, education or employment splits are not "
                         f"statistically sourced."),
            })
    return out
