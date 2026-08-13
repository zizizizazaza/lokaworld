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
           "美国", "美利坚合众国"),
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


def _add_coarse_dims(pool: Dict[str, Any]) -> None:
    """Append derived reporting groups to the pool, in place.

    Values are appended positionally to each record, so `dims` order stays the
    contract _build_sampler reads. A source value absent from a map falls back
    to 'Other' rather than being dropped — an unmapped category must stay
    visible, not silently vanish from the denominator.
    """
    # A packed pool ships its coarse groups already derived (see
    # scripts/build_pums_layer.py) — rewriting a multi-megabyte code string at
    # every start-up would be pure waste.
    if pool.get("format") == "packed_v1":
        pool["coarse_dims"] = [d for d in (pool.get("dims") or [])
                               if any(d == nd for _s, (nd, _m) in _COARSE_MAPS.items())]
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


def resolve(countries: Optional[List[Any]]) -> Optional[Dict[str, Any]]:
    """Return the record pool for this topic, or None to fall back.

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

    # Tier A — real individual records, full joint distribution.
    if key in _COUNTRY_ALIASES:
        pool = _load_pool(key)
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
    return out
