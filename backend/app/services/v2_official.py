"""Narrow statistical contracts. Remote inputs contain public series selectors only."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, datetime, timezone
import io
import json
import math
import re
from urllib.parse import urlencode

from .v2_public_data import _countries, _norm
from .horizon_utils import normalize_horizon


@dataclass(frozen=True)
class Series:
    provider: str
    dataset: str
    zh: str
    en: str
    aliases: str
    unit: str
    origin: str
    filters: tuple = ()
    age: int = 0

    @property
    def frequency(self):
        return "cohort" if self.age else "monthly"

    @property
    def code(self):
        return "/".join([self.dataset, *(v for k, v in self.filters)])

    @property
    def page(self):
        if self.provider == "fred":
            return "https://fred.stlouisfed.org/series/" + self.dataset
        return f"https://ec.europa.eu/eurostat/databrowser/view/{self.dataset}/default/table?lang=en"

    def url(self, iso):
        if self.provider == "fred":
            if iso != "USA":
                raise ValueError("US series only")
            return "https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + self.dataset
        params = dict(lang="en", geo=geo_code(iso), **dict(self.filters),
                      lastTimePeriod="8" if self.age else "60")
        return f"https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/{self.dataset}?" + urlencode(params)


# Explicit geographical coverage avoids sending arbitrary location strings.
EU = frozenset("AUT BEL BGR HRV CYP CZE DNK EST FIN FRA DEU GRC HUN IRL ITA LVA LTU LUX MLT NLD POL PRT ROU SVK SVN ESP SWE".split())


def geo_code(iso):
    if iso not in EU:
        raise ValueError("Unsupported statistical area")
    import pycountry
    return "EL" if iso == "GRC" else pycountry.countries.get(alpha_3=iso).alpha_2


def _us(code, zh, en, aliases, unit, agency="BLS"):
    return Series("fred", code, zh, en, aliases, unit, agency + " via FRED")


def _eu(code, zh, en, aliases, output_unit, **filters):
    return Series("eurostat", code, zh, en, aliases, output_unit, "Eurostat", tuple(filters.items()))


MONTHLY = (
    _us("UNRATE", "季调月度失业率", "Monthly unemployment rate, SA", "月度失业率|monthly unemployment rate", "%"),
    _us("CIVPART", "季调月度劳动参与率", "Monthly labor force participation rate, SA", "月度劳动参与率|monthly labor force participation rate", "%"),
    _us("CES0500000003", "私营非农雇员平均时薪（季调）", "Private nonfarm average hourly earnings, SA",
        "私营部门平均时薪|私营非农平均时薪|private sector average hourly earnings", "USD/hour"),
    _us("PAYEMS", "非农就业岗位总数（季调，千个）", "Total nonfarm payrolls, SA",
        "非农就业总人数|非农就业岗位总数|total nonfarm payrolls", "thousand jobs"),
    _us("JTSJOL", "非农职位空缺总数（季调，千个）", "Total nonfarm job openings, SA",
        "非农职位空缺数|职位空缺总数|total nonfarm job openings", "thousand openings"),
    _us("RSAFS", "零售与餐饮销售额（季调预估）", "Advance retail and food services sales, SA",
        "零售与餐饮销售额|零售和餐饮销售额|retail and food services sales", "million USD", "US Census Bureau"),
    _us("BABATOTALSAUS", "企业申请总数（季调）", "Total business applications, SA",
        "企业申请总数|商业申请数量|business applications|total business applications", "applications", "US Census Bureau"),
    _us("INDPRO", "工业生产指数（季调）", "Industrial production index, SA",
        "工业生产指数|industrial production index", "index 2022-100", "Federal Reserve"),
    _eu("une_rt_m", "季调月度失业率", "Monthly unemployment rate, SA",
        "月度失业率|monthly unemployment rate", "%", age="TOTAL", sex="T", unit="PC_ACT", s_adj="SA"),
    _eu("une_rt_m", "季调月度青年失业率（未满25岁）", "Monthly unemployment rate under 25, SA",
        "月度青年失业率|monthly youth unemployment rate", "%", age="Y_LT25", sex="T", unit="PC_ACT", s_adj="SA"),
    _eu("sts_trtu_m", "零售销量指数（季节及日历调整）", "Retail trade volume index, SCA",
        "零售销量指数|零售销售量指数|retail trade volume index", "index 2021-100",
        indic_bt="VOL_SLS", nace_r2="G47", s_adj="SCA", unit="I21"),
    _eu("sts_inpr_m", "工业生产指数（季节及日历调整）", "Industrial production index, SCA",
        "工业生产指数|industrial production index", "index 2021-100",
        indic_bt="PRD", nace_r2="B-D", s_adj="SCA", unit="I21"),
)

# Keep the population definition visible. Never equate a company with an individual.
SECTORS = {
    "B-S_X_O_S94": ("企业", "business", "新设企业|新创企业|新企业|new enterprises|enterprise"),
    "C": ("制造业企业", "manufacturing enterprise", "制造业新设企业|manufacturing business"),
    "F": ("建筑业企业", "construction enterprise", "建筑业新设企业|construction business"),
    "G47": ("零售业企业", "retail enterprise", "零售企业|retail business"),
    "I": ("住宿餐饮业企业", "accommodation and food service enterprise", "住宿餐饮企业"),
    "J62": ("计算机编程及咨询企业", "computer programming and consultancy enterprise", "计算机编程与咨询企业"),
}


def cohort_series(sector, years):
    zh, en, _ = SECTORS[sector]
    return Series("eurostat", "bd_size", f"{zh}成立后第{years}年存续率",
                  f"{years}-year {en} survival rate", "", "%", "Eurostat",
                  (("age", f"Y{years}"), ("sizeclas", "TOTAL"), ("indic_sbs", "ENT_SRVLR_BRTH_PC"),
                   ("nace_r2", sector)), years)


def catalogue():
    yield from MONTHLY
    for sector in SECTORS:
        for age in range(1, 6):
            yield cohort_series(sector, age)


def match(spec):
    if spec.get("plans") or "cohort" in spec or "history" in spec:
        return
    label, target = _norm(spec.get("requested_metric")), _norm(spec.get("target"))
    horizon = normalize_horizon(spec.get("time_horizon"), strict=True)
    if not horizon or horizon[-1] not in "my" or not label or not target:
        return
    months = int(horizon[:-1]) * (12 if horizon.endswith("y") else 1)
    try:
        names = _countries()
    except ImportError:
        return
    explicit = [names.get(_norm(c)) for c in spec.get("explicit_countries", [])]

    def subject(text, aliases):
        if text in names:
            return names[text]
        for a in sorted(aliases, key=len, reverse=True):
            if text.endswith(a):
                country = text[:-len(a)].removesuffix("的")
                if country in names:
                    return names[country]

    if months <= 12:
        for item in MONTHLY:
            labels = {_norm(v) for v in (item.zh, item.en, *item.aliases.split("|"))}
            if months < 12 and item.dataset in ("UNRATE", "CIVPART", "une_rt_m"):
                labels.update(x.removeprefix("月度").removeprefix("monthly") for x in list(labels))
            iso = subject(target, labels)
            if not iso or (label not in labels and subject(label, labels) != iso) or any(x != iso for x in explicit):
                continue
            if (item.provider == "fred" and iso == "USA") or (item.provider == "eurostat" and iso in EU):
                return item, iso
    if months % 12 or months > 60:
        return
    years = months // 12
    for code, (zh, en, extra) in SECTORS.items():
        sectors = {_norm(s) for s in (zh, en, *extra.split("|"))}
        suffixes = {"存活率", "存续率", "生存率", "survivalrate"}
        suffixes |= {f"{years}年" + s for s in ("存活率", "存续率", "生存率")}
        suffixes.add(f"{years}-yearsurvivalrate")
        qualified = {s+p for s in sectors for p in suffixes}
        if target in names:
            if label not in qualified:
                continue
            iso = names[target]
        else:
            iso = subject(target, sectors)
            if label not in suffixes:
                continue
        if iso in EU and all(x == iso for x in explicit):
            return cohort_series(code, years), iso



def display_unit(unit):
    return re.sub(r"^index (\d{4})-100$", r"(\1=100)", unit)


def month_id(period):
    if not re.fullmatch(r"\d{4}-(?:0[1-9]|1[0-2])", period):
        raise ValueError("Invalid month")
    return int(period[:4])*12 + int(period[-2:]) - 1


def month_label(value):
    return f"{value//12:04d}-{value%12+1:02d}"


def _pairs(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate keys")
    return obj


def _estat(item, iso, raw, now):
    data = json.loads(raw, object_pairs_hook=_pairs)
    expected = dict(freq="A" if item.age else "M", geo=geo_code(iso), **dict(item.filters))
    dims, ids = data["dimension"], data["id"]
    if (data["class"] != "dataset" or data["source"] != "ESTAT" or data["version"] != "2.0"
            or set(dims) != set(expected) | {"time"} or len(ids) != len(dims) or set(ids) != set(dims)):
        raise ValueError("Wrong Eurostat dataset")
    for name, value in expected.items():
        if dims[name]["category"]["index"] != {value: 0}:
            raise ValueError("Wrong Eurostat dimension")
    axis = dims["time"]["category"]["index"]
    if (not isinstance(axis, dict) or set(axis.values()) != set(range(len(axis)))
            or data["size"] != [len(axis) if key == "time" else 1 for key in ids]):
        raise ValueError("Ambiguous period mapping")
    updated = datetime.fromisoformat(data["updated"])
    if not updated.tzinfo or updated > now:
        raise ValueError("Invalid dataset timestamp")
    values, statuses = data["value"], data.get("status") or {}
    if not isinstance(values, dict) or not isinstance(statuses, dict):
        raise ValueError("Invalid observations")
    if (set(values) | set(statuses)) - {str(x) for x in axis.values()}:
        raise ValueError("Observation outside time axis")
    observations = []
    for period, index in axis.items():
        value = values.get(str(index))
        if value is None:
            continue
        flag = str(statuses.get(str(index), "")).strip()
        if type(value) not in (int, float):
            raise ValueError("Non-numeric observation")
        # Breaks and suppressed values must not be interpolated. Keep the first
        # observation on the new definition but never cross it during training.
        if re.fullmatch("[bep]*", flag):
            observations.append((period, value, flag))
    return observations, updated.astimezone(timezone.utc).date().isoformat()


def _fred(item, raw):
    reader = csv.reader(io.StringIO(raw))
    if next(reader, None) != ["observation_date", item.dataset]:
        raise ValueError("Incorrect series")
    observations = []
    for period, value in reader:
        if not re.fullmatch(r"\d{4}-\d{2}-01", period):
            raise ValueError("Expected monthly observations")
        if value not in ("", "."):
            observations.append((period[:7], float(value), ""))
    # FRED CSV contains observation dates, not release timestamps.
    return observations, None


def validate(item, rows, today):
    limit = 100 if item.unit == "%" else 1e12
    seen = {}
    cutoff = today.year if item.age else month_id(today.strftime("%Y-%m"))
    for period, value, flag in rows:
        if item.age and not re.fullmatch(r"[12]\d{3}", period):
            raise ValueError("Invalid cohort year")
        t = int(period) if item.age else month_id(period)
        if (t > cutoff or t in seen or type(value) not in (int, float) or not math.isfinite(value)
                or not 0 <= value <= limit or not re.fullmatch("[bep]*", flag)):
            raise ValueError("Bad point")
        if t < cutoff:
            seen[t] = [period, value, flag]
    if not seen:
        raise ValueError("Empty or incomplete")
    return [seen[t] for t in sorted(seen)[-(8 if item.age else 60):]]


def fetch(item, iso, get, now):
    raw = get(item.url(iso))
    points, updated = _fred(item, raw) if item.provider == "fred" else _estat(item, iso, raw, now)
    series = validate(item, points, now.date())
    if updated and updated[:len(series[-1][0])] < series[-1][0]:
        raise ValueError("Dataset predates observations")
    return dict(iso=iso, provider=item.provider, origin=item.origin, unit=item.unit, points=series,
                updated=updated, retrieved_at=now.isoformat(timespec="seconds"), code=item.code)


def lag(item, period, today):
    return today.year-int(period) if item.age else month_id(today.strftime("%Y-%m"))-month_id(period)


def usable(item, period, today):
    # Enterprise follow-up is annual. A complete cohort takes longer to publish.
    return 1 <= lag(item, period, today) <= (2 if item.age else 3)


def selected(spec, now):
    from .v2_crosscheck import stationary
    raw = spec.get("baseline_anchors") or {}
    found = match(spec)
    if (not found or not raw.get("public") or raw.get("status") != "ok" or spec.get("has_doc_grounding")
            or spec.get("shock_magnitude") is not None or not stationary(str(spec.get("event") or "").strip())):
        return
    item, iso = found
    official = [r for r in raw["anchors"] if r.get("role") in ("monthly", "cohort")]
    if len(official) != 1:
        return
    row = official[0]
    try:
        points = validate(item, row["points"], now.date())
        updated = row["updated"]
        stamp = datetime.fromisoformat(row["retrieved_at"])
        if (row.get("verified") is not True or row.get("iso") != iso or row.get("code") != item.code
                or row.get("provider") != item.provider or row.get("origin") != item.origin
                or row.get("check") != "single" or row.get("source") != item.page
                or row.get("role") != item.frequency or row.get("unit") != item.unit
                or row.get("id") != ("S9003" if item.provider == "fred" else "S9004")
                or row["points"] != points or row["value"] != points[-1][1] or row["as_of"] != points[-1][0]
                or not stamp.tzinfo or stamp > now or not usable(item, row["as_of"], now.date())
                or row["as_of"] > stamp.date().isoformat()[:len(row["as_of"])]
                or (item.provider == "eurostat" and (date.fromisoformat(updated) > stamp.date()
                    or updated[:len(row["as_of"])] < row["as_of"]))):
            return
    except (KeyError, ValueError, OverflowError, TypeError, AttributeError):
        return
    history = []
    for t, value, flag in reversed(points):
        if lag(item, t, now.date()) != lag(item, row["as_of"], now.date()) + len(history):
            break
        history.append(value)
        if "b" in flag:
            break
    return item, row, history[::-1]



def estimate(spec, result):
    """Extrapolate a measured national series, with no causal claims or language-model estimates."""
    from statistics import mean, median
    from .v2_statistics import _linear, _result
    now = datetime.now(timezone.utc)
    chosen = selected(spec, now)
    metric = result["metric"]

    def decline(zh, en):
        metric.update(reason_zh=zh, reason_en=en)
        return result

    if not chosen:
        return decline("未取得与题目条件和时间一致的近期官方数据。国家统计不能直接估计新事件的影响。",
                       "No recent official data matched the conditions and period. National levels cannot measure a new intervention.")
    item, row, history = chosen
    sid, iso, last = row["id"], row["iso"], row["as_of"]
    stats = dict(series_code=item.code, provider=item.provider, last_period=last,
                 baseline_value=history[-1], observations=len(history))
    if item.age:
        if len(history) < 3:
            return decline("同一统计口径下的连续企业批次不足三期，暂不推算存续率。",
                           "Fewer than three comparable enterprise cohorts are available.")
        values = history[-3:]
        year = now.year + item.age
        value = median(values)
        stats.update(forecast_year=year, cohort_age=item.age, cohort_birth_year=now.year,
                     recent_rates=values, forecast_period=str(year))
        rates = ", ".join(f"{x:g}%" for x in values)
        stats.update(zh=[
            f"[{sid}] {iso} 以同一行业、同一企业年龄的存续企业数除以对应出生年的新设企业数。统计覆盖各规模企业，行业范围为 NACE Rev. 2 {dict(item.filters)['nace_r2']}。",
            f"截至 {last} 年的三个连续批次，存续率依次为 {rates}。取中位数 {value:g}%，各批次等权。核对 {now.year} 年新设企业在 {year} 年的实际存续率。"],
            en=[f"[{sid}] {iso} counts surviving enterprises relative to births in the corresponding year, across sizes within NACE Rev. 2 {dict(item.filters)['nace_r2']}.",
                f"The three consecutive cohorts through {last} recorded {rates}. Their equally weighted median is {value:g}%. Compare it with survival in {year} for enterprises born in {now.year}."])
        metric.update(kind="cohort_level", target="enterprise_survival", unit="%",
                      label_zh=f"{iso} {now.year} 年新设{item.zh}", label_en=f"{iso} {item.en} for the {now.year} birth cohort")
        method = "cohort_median"
        limitation = ("按同地区同业的历史批次估计。企业存续不等于盈利，也不能代表个人项目的成功概率。",
                      "This historical rate describes continued activity in a national cohort. It cannot establish profitability or an individual venture's odds.")
        display = f"{value:g}%"
    else:
        horizon = normalize_horizon(spec["time_horizon"], strict=True)
        months = 12 if horizon.endswith("y") else int(horizon[:-1])
        target = month_id(now.strftime("%Y-%m")) + months
        ahead = target - month_id(last)
        period = month_label(target)
        # Missing months keep their real calendar positions. Skip any fold that
        # lacks a training value or outcome. Do not cross a definition break.
        observations = {}
        for t, y, flag in reversed(row["points"]):
            observations[month_id(t)] = y
            if "b" in flag:
                break
        last_index = month_id(last)
        def window(end):
            return [observations.get(j) for j in range(end-11, end+1)]
        training = window(last_index)
        folds = []
        for index in range(last_index, max(min(observations), last_index-36), -1):
            if index not in observations:
                continue
            values = window(index-ahead)
            if None not in values:
                folds.append((values, observations[index], month_label(index)))
            if len(folds) == 12:
                break
        if None in training or len(folds) < 12:
            return decline("同口径连续月度数据不足，无法完成十二次同跨度回测。",
                           "Too few comparable monthly observations for twelve matched-horizon tests.")
        models = {"persistence": lambda x: x[-1], "linear_trend": lambda x: _linear(x, ahead)}
        if ahead <= 12:
            models["seasonal_naive"] = lambda x: x[ahead-13]
        errors = {name: mean(abs(fn(x)-y) for x, y, _ in folds) for name, fn in models.items()}
        method = min(errors, key=errors.get)
        value = models[method](training)
        if (not math.isfinite(value) or not 0 <= value <= (100 if item.unit == "%" else 1e12)
                or errors[method] > .30 * mean(history[-12:]) or item.unit == "%" and errors[method] > 5):
            return decline("同跨度回测误差过大或预测越界，仅展示观测数据。",
                           "Forecast out of bounds or unreliable at this horizon. Showing observations only.")
        value = round(value, 0 if item.unit == "applications" else 2)
        label = {"linear_trend": ("线性趋势", "linear trend"), "persistence": ("沿用末值", "last observation"),
                 "seasonal_naive": ("上年同月", "same month last year")}
        stats.update(forecast_period=period, steps=ahead, folds=12, mae=errors,
                     validation_periods=[t for _, _, t in folds], observations=len(observations))
        def compare(index):
            return ", ".join(f"{label[key][index]} {err:,.3g}" for key, err in errors.items())
        shown = display_unit(item.unit)
        unit = "个百分点" if item.unit == "%" else shown
        en_unit = "percentage points" if item.unit == "%" else shown
        stats.update(zh=[f"[{sid}] {iso} 最近完整月为 {last}，观测值 {history[-1]:,} {shown}。纳入发布滞后，推至 {period} 共跨 {ahead} 个月。",
                         f"十二次同跨度滚动回测的平均绝对误差（{unit}）分别为 {compare(0)}。采用{label[method][0]}。"],
                     en=[f"[{sid}] The latest complete month for {iso} was {last} at {history[-1]:,} {shown}. Allowing for publication lag, {period} is {ahead} steps ahead.",
                         f"Mean absolute errors over twelve matched-horizon tests ({en_unit}) were {compare(1)}. Selected {label[method][1]}."])
        metric.update(kind="monthly_level", target="monthly", unit=item.unit, label_zh=f"{iso} {period} {item.zh}",
                      label_en=f"{iso} {period} {item.en}")
        limitation = ("这是全国单月水平的基线。回测使用本次取得的数据版本，后续发布和修订可能改变判断。",
                      "A national monthly baseline using today's data vintage. Releases and revisions may change the result.")
        display = f"{value:,.2f}".rstrip("0").rstrip(".") + ("" if item.unit == "%" else " ") + shown
        if month_id(folds[0][2]) - month_id(folds[-1][2]) > 11 or folds[0][2] != last:
            stats["zh"].append(f"跳过缺测窗口，未填补缺值。回测目标月份分布在 {folds[-1][2]} 至 {folds[0][2]}，并非连续十二个月。")
            stats["en"].append(f"Incomplete windows were skipped without imputation. Test months span {folds[-1][2]} to {folds[0][2]} and are not consecutive.")
    if any("e" in f or "p" in f for _, _, f in row["points"][-stats["observations"]:]):
        stats["zh"].append("序列包含暂定值或估计值，发布正式结果后需复核。")
        stats["en"].append("The series includes provisional or estimated values. Recheck final releases.")
    result["primary_metric_label"] = metric["label_zh"]
    return _result(result, method, value, display, *limitation, stats, [sid])
