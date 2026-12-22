"""Annual public series. Only fixed providers receive an ISO code and indicator ID."""
from __future__ import annotations

import csv
import io
import json
import math
import os
import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from functools import lru_cache
from time import monotonic
from unicodedata import normalize

import requests

from . import v2_baseline_cache as cache


@dataclass(frozen=True)
class Indicator:
    zh: str
    en: str
    unit: str
    aliases: str
    low: float
    high: float
    wb: str = ""
    owid: tuple = ()  # chart, metadata unit, CSV value column, source signature
    origin: str = ""


# Registry entries describe measures, NOT assumptions, forecasts or scenarios.
INDICATORS = (
    Indicator("城镇化率", "Urban population share", "%", "城市化率|城镇人口占比|城市人口占比|urbanization rate|urbanisation rate",
              0, 100, "SP.URB.TOTL.IN.ZS", ("share-of-population-urban", "%", "Urban", "United Nations"), "UN WUP"),
    Indicator("总人口", "Total population", "people", "人口总数|人口数量|人口|population", 1, 12e9, "SP.POP.TOTL"),
    Indicator("实际GDP年增长率", "Real GDP growth", "%", "GDP增长率|GDP增速|GDP年增长率|实际GDP增长率|GDP growth|annual GDP growth", -100, 1000, "NY.GDP.MKTP.KD.ZG"),
    Indicator("年度消费价格通胀率", "Annual CPI inflation", "%", "通胀率|通货膨胀率|CPI年增长率|inflation rate|CPI inflation", -100, 1e7, "FP.CPI.TOTL.ZG"),
    Indicator("失业率（ILO模型估计）", "Unemployment rate (ILO estimate)", "%", "失业率|总失业率|unemployment rate", 0, 100, "SL.UEM.TOTL.ZS"),
    Indicator("青年失业率（15至24岁，ILO估计）", "Youth unemployment rate (ILO, ages 15–24)", "%", "青年失业率|youth unemployment rate", 0, 100, "SL.UEM.1524.ZS"),
    Indicator("互联网使用人口占比", "Internet users as share of population", "%", "互联网普及率|互联网使用率|internet penetration", 0, 100, "IT.NET.USER.ZS"),
    Indicator("出生时预期寿命", "Life expectancy at birth", "years", "人均预期寿命|预期寿命|life expectancy", 0, 130, "SP.DYN.LE00.IN"),
    Indicator("总和生育率", "Total fertility rate", "births/woman", "总生育率|fertility rate", 0, 15, "SP.DYN.TFRT.IN"),
    Indicator("年度二氧化碳排放量", "Annual CO2 emissions", "tonnes", "二氧化碳排放量|CO2排放量|CO2 emissions", -1e9, 1e11,
              owid=("annual-co2-emissions-per-country", "tonnes", "Annual CO₂ emissions", "Global Carbon Budget")),
    Indicator("人均二氧化碳排放量", "CO2 emissions per capita", "t/person", "人均CO2排放量|per capita CO2 emissions", -500, 500,
              owid=("co-emissions-per-capita", "tonnes per person", "CO₂ emissions per capita", "Global Carbon Budget")),
    Indicator("年人均工作时长", "Annual working hours per worker", "hours/worker", "年人均工时|人均年工作时间|人均年工时|annual working hours", 1, 8784,
              owid=("annual-working-hours-per-worker", "hours per worker", "Working hours per worker", "Penn World Table")),
    Indicator("可再生能源发电占比", "Share of electricity from renewables", "%", "可再生能源发电比例|renewable electricity share", 0, 100,
              owid=("electricity-mix?frequency=annual&metric=share_of_generation&source=renewables", "%", "Renewables", "Ember")),
    Indicator("自雇者占就业人口比例", "Self-employed share of employment", "%",
              "自雇率|自雇就业占比|self-employment rate", 0, 100, "SL.EMP.SELF.ZS", origin="ILO modelled estimates"),
    Indicator("受薪雇员占就业人口比例", "Wage and salaried employment share", "%",
              "受薪就业占比|wage employment share", 0, 100, "SL.EMP.WORK.ZS", origin="ILO modelled estimates"),
    Indicator("雇主占就业人口比例", "Employers as a share of employment", "%",
              "雇主就业占比|employer share of employment", 0, 100, "SL.EMP.MPYR.ZS", origin="ILO modelled estimates"),
    Indicator("15岁及以上人口就业率", "Employment to population ratio 15+", "%",
              "15岁以上就业人口比|employment to population ratio", 0, 100, "SL.EMP.TOTL.SP.ZS", origin="ILO modelled estimates"),
    Indicator("15岁及以上劳动参与率", "Labor force participation rate 15+", "%",
              "劳动参与率|labor force participation rate", 0, 100, "SL.TLF.CACT.ZS", origin="ILO modelled estimates"),
    Indicator("服务业就业占比", "Services employment share", "%",
              "服务业就业人口占比|share of employment in services", 0, 100, "SL.SRV.EMPL.ZS", origin="ILO modelled estimates"),
    Indicator("工业就业占比", "Industry employment share", "%",
              "工业就业人口占比|industrial employment share", 0, 100, "SL.IND.EMPL.ZS", origin="ILO modelled estimates"),
    Indicator("农业就业占比", "Agricultural employment share", "%",
              "农业就业人口占比|agriculture employment share", 0, 100, "SL.AGR.EMPL.ZS", origin="ILO modelled estimates"),
    Indicator("制造业增加值占GDP比重", "Manufacturing value added as share of GDP", "%",
              "制造业占GDP比重|manufacturing share of GDP", 0, 100, "NV.IND.MANF.ZS"),
    Indicator("服务业增加值占GDP比重", "Services value added as share of GDP", "%",
              "服务业占GDP比重|services share of GDP", 0, 100, "NV.SRV.TOTL.ZS"),
    Indicator("工业（含建筑业）增加值占GDP比重", "Industry including construction as share of GDP", "%",
              "工业含建筑业增加值占GDP比重", 0, 100, "NV.IND.TOTL.ZS"),
    Indicator("住户及非营利机构消费支出占GDP比重", "Household and NPISH consumption as share of GDP", "%",
              "居民消费支出占GDP比重|household consumption share of GDP", 0, 500, "NE.CON.PRVT.ZS"),
    Indicator("住户及非营利机构人均消费支出（2015年不变美元）", "Household and NPISH consumption per capita in constant 2015 USD", "2015 USD/person",
              "人均消费支出（2015年不变美元）|real household consumption per capita", 0, 1e7, "NE.CON.PRVT.PC.KD"),
    Indicator("人均GDP（现价美元）", "GDP per capita in current USD", "USD/person",
              "人均GDP（美元）|GDP per capita USD", 0, 1e7, "NY.GDP.PCAP.CD"),
    Indicator("进出口总额占GDP比重", "Trade as share of GDP", "%",
              "贸易占GDP比重|trade to GDP ratio", 0, 5000, "NE.TRD.GNFS.ZS"),
    Indicator("每百人移动通信订阅数", "Mobile cellular subscriptions per 100 people", "subscriptions/100 people",
              "每百人移动电话订阅数", 0, 2000, "IT.CEL.SETS.P2"),
    Indicator("每百人固定宽带订阅数", "Fixed broadband subscriptions per 100 people", "subscriptions/100 people",
              "每百人固定宽带用户数", 0, 1000, "IT.NET.BBND.P2"),
)


def _norm(value):
    return re.sub(r"\s+", "", normalize("NFKC", str(value or "")).casefold())


@lru_cache(maxsize=1)
def _countries():
    from babel import Locale
    import pycountry
    zh, en = Locale.parse("zh"), Locale.parse("en")
    names = {}
    for c in pycountry.countries:
        for name in (c.alpha_3, c.name, zh.territories.get(c.alpha_2), en.territories.get(c.alpha_2)):
            if name:
                names[_norm(name)] = c.alpha_3
    names.update(uk="GBR", us="USA")
    return names


def match(spec):
    """Require an unambiguous national subject. No prefix matching on cities or subsets."""
    if spec.get("plans") or "cohort" in spec or "history" in spec:
        return
    label, target = _norm(spec.get("requested_metric")), _norm(spec.get("target"))
    for ind in INDICATORS:
        aliases = {_norm(v) for v in (ind.zh, ind.en, *ind.aliases.split("|"))}
        if not any(label.endswith(a) for a in aliases):
            continue
        try:
            names = _countries()
        except ImportError:
            return
        def subject(text):
            if text in names:
                return names[text]
            for suffix in sorted(aliases, key=len, reverse=True):
                if text.endswith(suffix):
                    country = text[:-len(suffix)].removesuffix("的")
                    if country in names:
                        return names[country]
        iso = subject(target)
        if (iso and (label in aliases or subject(label) == iso)
                and all(names.get(_norm(c)) == iso for c in spec.get("explicit_countries", []))):
            return ind, iso


def _download(url):
    limit, start = 6_000_000, monotonic()
    with requests.get(url, timeout=(3, 10), allow_redirects=False, stream=True) as response:
        if response.status_code != 200:
            raise ValueError("HTTP status")
        buf = bytearray()
        for part in response.iter_content(65536):
            if len(buf) + len(part) > limit or monotonic() - start > 12:
                raise ValueError("response budget")
            buf.extend(part)
        return buf.decode("utf-8-sig")


def _urls(ind, iso, provider):
    if provider == "wb":
        return (f"https://api.worldbank.org/v2/country/{iso}/indicator/{ind.wb}?format=json&per_page=100",)
    slug, sep, query = ind.owid[0].partition("?")
    base = "https://ourworldindata.org/grapher/" + slug
    return (base + ".metadata.json" + sep + query, base + ".csv" + sep + query)


def _page(ind, iso, provider):
    if provider in ("fred", "eurostat"):
        return ind.page
    if provider == "wb":
        return f"https://data.worldbank.org/indicator/{ind.wb}?locations={iso}"
    return "https://ourworldindata.org/grapher/" + ind.owid[0]


def _check(points, ind, today):
    values = {}
    for year, raw in points:
        if not re.fullmatch(r"[0-9]{4}", str(year)):
            raise ValueError("year")
        y = int(year)
        if raw is None or raw == "":
            continue
        if isinstance(raw, bool) or y in values or y < 1 or y > today.year:
            raise ValueError("period")
        value = float(raw)
        if not math.isfinite(value) or not ind.low <= value <= ind.high:
            raise ValueError("bounds")
        if y < today.year:
            values[y] = value
    if not values:
        raise ValueError("no complete year")
    return [[y, values[y]] for y in sorted(values)[-20:]]


def _fetch(ind, iso, provider, get, today):
    urls = _urls(ind, iso, provider)
    if provider == "wb":
        meta, data = json.loads(get(urls[0]))
        if str(meta["sourceid"]) != "2" or not isinstance(data, list):
            raise ValueError("dataset")
        points = []
        for row in data:
            if (row["indicator"]["id"] != ind.wb or row["countryiso3code"] != iso
                    or row.get("unit") not in ("", None, ind.unit)):
                raise ValueError("indicator")
            if not row.get("obs_status"):
                points.append((row["date"], row["value"]))
        updated = meta["lastupdated"]
        origin = ind.origin or "World Bank WDI"
    else:
        slug, unit, field, signature = ind.owid
        meta = json.loads(get(urls[0]))
        columns = [c for c in meta["columns"].values() if c.get("unit") == unit]
        if len(columns) != 1 or signature not in columns[0]["citationShort"]:
            raise ValueError("definition")
        if meta["chart"]["originalChartUrl"].rstrip("/") != _page(ind, iso, provider):
            raise ValueError("chart")
        updated = columns[0]["lastUpdated"]
        origin = ind.origin or signature
        rows = csv.DictReader(io.StringIO(get(urls[1])))
        if not rows.fieldnames or not {"Code", "Year", field}.issubset(rows.fieldnames):
            raise ValueError("columns")
        points = [(r["Year"], r[field]) for r in rows if r["Code"] == iso]
    series = _check(points, ind, today)
    revised = date.fromisoformat(updated)
    if revised.year < series[-1][0] or revised > today:
        raise ValueError("update date")
    return dict(provider=provider, iso=iso, updated=updated, points=series, origin=origin,
                unit=ind.unit, retrieved_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))


def _read(ind, iso, provider, get, cancel, today, calls):
    specialized = provider in ("fred", "eurostat")
    if specialized:
        from . import v2_official
        key = f"official-v1/{ind.frequency}/{provider}/{ind.code}/{iso}/{today:%Y-%m}"
    else:
        key = f"annual-v1/{today.year}/{provider}/{ind.wb if provider == 'wb' else ind.owid[0]}/{iso}"
    registry = None
    if get is None:
        from .. import v2_registry as registry
    ttl = cache.setting("LOKA_V2_CACHE_HOURS", 168, 720)

    def counted(url):
        calls[provider] += 1
        return (get or _download)(url)

    def fetch():
        try:
            if registry and ttl:
                previous = registry.as_of(key, datetime.now(timezone.utc), ttl)
                if previous and previous.get("source") == _page(ind, iso, provider):
                    return dict(status="ok", anchors=[previous])
            entry = (v2_official.fetch(ind, iso, counted, datetime.now(timezone.utc)) if specialized
                     else _fetch(ind, iso, provider, counted, today))
            if registry:
                entry["observation_id"] = registry.store(key, ind, entry, _page(ind, iso, provider))
            return dict(status="ok", anchors=[entry])
        except (KeyError, IndexError, TypeError, AttributeError, ValueError, OverflowError,
                csv.Error, requests.RequestException, OSError):
            return dict(status="unavailable", anchors=[])
    data = cache.cached(cache.for_request(False, get is not None), key, fetch, cancel)
    if not data.get("anchors"):
        return
    entry = data["anchors"][0]
    if specialized:
        period, value, flag = entry["points"][-1]
        fresh = v2_official.usable(ind, period, today)
        return dict(entry, id="S9003" if provider == "fred" else "S9004", as_of=period,
                    value=value, status_flag=flag, title=ind.origin + " · " + ind.en, source=ind.page,
                    cache="hit" if not calls[provider] else data["cache"], role=ind.frequency,
                    freshness=ind.frequency if fresh else "stale", verified=True,
                    metric_zh=ind.zh, metric_en=ind.en, scope_zh=iso, scope_en=iso, eligible=False, check="single")
    y, value = entry["points"][-1]
    return dict(entry, id="S9001" if provider == "wb" else "S9002", as_of=str(y), value=value,
                title=("World Bank · " if provider == "wb" else "OWID · ") + ind.en,
                source=_page(ind, iso, provider), cache="hit" if not calls[provider] else data["cache"],
                role="annual", verified=True, metric_zh=ind.zh, metric_en=ind.en,
                scope_zh=iso, scope_en=iso, eligible=False, check="single")


def _consistent(first, second):
    # The only overlapping provider definitions are currently percentage series.
    # Compare the last three common observations, allowing for rounding.
    other = dict(first["points"])
    overlaps = [abs(v-other[y]) for y, v in second["points"] if y in other]
    return bool(overlaps) and max(overlaps[-3:]) <= .1


def retrieve(spec, get=None, cancel=None):
    """One series per provider, shared across questions. Aggregators can share an origin."""
    from . import v2_official
    from .v2_evidence import network_disabled
    if network_disabled() or os.getenv("LOKA_V2_PUBLIC_DATA", "1").strip().lower() in ("0", "false", "off"):
        return
    today = datetime.now(timezone.utc).date()
    new = v2_official.match(spec)
    if new:
        ind, iso = new
        calls = {ind.provider: 0}
        if cancel:
            cancel()
        row = _read(ind, iso, ind.provider, get, cancel, today, calls)
        return dict(anchors=[row] if row else [], calls=calls, errors=[] if row else [ind.provider],
                    series_type=ind.frequency)
    found = match(spec)
    if not found:
        return
    ind, iso = found
    rows, errors, calls = [], [], dict(wb=0, owid=0)
    for key, configured in (("wb", ind.wb), ("owid", ind.owid)):
        if not configured:
            continue
        if cancel:
            cancel()
        row = _read(ind, iso, key, get, cancel, today, calls)
        if row:
            rows.append(row)
        else:
            errors.append(key)
    for row in rows:
        row["freshness"] = "annual" if int(row["as_of"]) >= today.year-2 else "stale"
    if len(rows) == 2:
        check = ("conflict" if not _consistent(*rows) else
                 "shared" if rows[0]["origin"] == rows[1]["origin"] else "single")
        for row in rows:
            row["check"] = check
    return dict(anchors=rows, calls=calls, errors=errors)


def eligible_series(spec):
    """Recheck data stored with a world before using it as a forecast input."""
    from .v2_crosscheck import stationary
    raw = spec.get("baseline_anchors") or {}
    if not raw.get("public") or raw.get("status") != "ok":
        return
    found = match(spec)
    if (not found or spec.get("has_doc_grounding") or spec.get("shock_magnitude") is not None
            or not stationary(str(spec.get("event") or "").strip())
            or spec.get("time_horizon") not in ("12m", "1y")):
        return
    ind, iso = found
    today = datetime.now(timezone.utc).date()
    valid = []
    for row in raw.get("anchors", []):
        if row.get("role") != "annual":
            continue
        provider = row.get("provider")
        if provider not in ("wb", "owid") or not getattr(ind, provider):
            return
        expected = _page(ind, iso, provider)
        if (row.get("verified") is not True or row.get("iso") != iso or row.get("unit") != ind.unit or
                row.get("id") != ("S9001" if provider == "wb" else "S9002") or
                row.get("check") not in ("shared", "single") or row.get("source") != expected):
            return
        try:
            pts = _check(row["points"], ind, today)
            y, value = pts[-1]
            if (row["points"] != pts or str(y) != row["as_of"] or row["value"] != value
                    or not y <= date.fromisoformat(row["updated"]).year <= today.year
                    or date.fromisoformat(row["updated"]) > today):
                return
        except (TypeError, KeyError, ValueError, OverflowError):
            return
        if y < today.year - 2:
            continue
        valid.append((y, row))
    if not valid:
        return
    # Recheck overlap independently of the status saved at retrieval time.
    if len(valid) > 1:
        if len(valid) != 2 or valid[0][1]["provider"] == valid[1][1]["provider"]:
            return
        if not _consistent(valid[0][1], valid[1][1]):
            return
    # Never average across aggregators. Use the freshest complete series.
    _, row = max(valid, key=lambda pair: pair[0])
    return ind, row, today.year + 1


def merge(public, search=None):
    rows = public["anchors"]
    hits = [a["cache"] for a in rows]
    result = dict(search or dict(status="unavailable", provider="public", anchors=[], queries=[],
                                 web_hits_count=0, calls={"llm": 0, "search": 0},
                                 cache="hit" if hits and all(h == "hit" for h in hits) else "miss"))
    result["public"] = dict(calls=public["calls"], errors=public["errors"],
                            cache={r["provider"]: r["cache"] for r in rows})
    if public.get("series_type"):
        result["public"]["series_type"] = public["series_type"]
    if rows:
        result.update(status="ok", anchors=[*rows, *result["anchors"]])
    return result
