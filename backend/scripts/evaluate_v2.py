"""Offline V2 routing checks. No model, production DB, credentials or network required."""
import argparse
import json
import os
import sys
import types
from datetime import datetime, timezone
from pathlib import Path


def load_engine():
    # Import only the light service modules, without starting Flask.
    for name in ("app", "app.services", "app.utils"):
        package = types.ModuleType(name)
        package.__path__ = [str(Path(__file__).resolve().parents[1] / name.replace(".", "/"))]
        sys.modules[name] = package
    from app.services import v2_engine
    return v2_engine


def trials(engine):
    # Exact proportions and adversarial horizon substitutions.
    for i, metric in enumerate("转化率 留存率 流失率 通过率 续费率 存活率 完成率 退款率 退货率 获批率 录取率 复购率 出勤率 注册率".split()):
        for history in ("30d", "90d"):
            k = i*7
            slots = dict(event="维持现状", target="下批参与者", metric=metric,
                         cohort=dict(metric=metric, horizon=history, successes=k, trials=100))
            yield (f"{metric}/{history}", slots, "30d", f"{k}%" if history == "30d" else None, None)

    # These are synthetic observations, with a known held-out linear continuation.
    year = datetime.now(timezone.utc).year
    for metric, code, unit, base in [
        ("population", "SP.POP.TOTL", " people", 24000),
        ("失业率", "SL.UEM.TOTL.ZS", "%", 35),
        ("life expectancy", "SP.DYN.LE00.IN", " years", 70),
        ("互联网普及率", "IT.NET.USER.ZS", "%", 60),
        ("urbanization rate", "SP.URB.TOTL.IN.ZS", "%", 50),
    ]:
        def fixture(url, code=code, base=base):
            if "worldbank.org" not in url:
                raise ValueError("offline, single source")
            return json.dumps([dict(sourceid=2, lastupdated=f"{year}-01-01"),
                               [dict(indicator=dict(id=code), countryiso3code="BRA",
                                     date=str(y), value=base+y-year) for y in range(year-20,year)]])
        for event in ("status quo", "new regulations"):
            slots = dict(event=event, target="Brazil", metric=metric)
            expected = f"{base+1:,}{unit}" if event == "status quo" else None
            yield (metric+"/"+event, slots, "12m", expected, fixture)


def holdout(path):
    """Hide the final two years, including the label, before choosing the method."""
    from app.services.v2_public_data import eligible_series
    from app.services.v2_statistics import fit_annual
    world = json.loads(path.read_text(encoding="utf8"))
    selected = eligible_series(world)
    if not selected:
        return dict(file=path.name, status="ineligible")
    ind, row, _ = selected
    pts = row["points"]
    last = pts[-1][0]
    values = []
    for y, value in reversed(pts):
        if y != last-len(values):
            break
        values.append(value)
    values.reverse()
    result = dict(country=row["iso"], metric=ind.zh, unit=ind.unit,
                  train_end=last-2, held_out_year=last, actual=values[-1])
    fitted = fit_annual(ind, values[:-2], 2)
    if not fitted:
        return dict(result, status="abstained")
    method, forecast, _, _ = fitted
    baseline = round(values[-3], 0 if ind.unit in ("people", "tonnes") else 2)
    return dict(result, status="scored", method=method, prediction=forecast,
                error=abs(forecast-values[-1]), persistence_error=abs(baseline-values[-1]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--holdout", type=Path, nargs="+", help="Stored annual world JSON files")
    args = parser.parse_args()
    os.environ.update(LOKA_V2_CACHE_HOURS="0", LOKA_V2_SEARCH_LIMIT="0", LOKA_V2_PUBLIC_DATA="1")
    os.environ.pop("LOKA_BENCHMARK_NO_LEAK", None)
    engine = load_engine()
    if args.holdout:
        print(json.dumps([holdout(p) for p in args.holdout], ensure_ascii=False, indent=2))
        return 0
    total = expected_direct = direct = unsupported = 0
    failures = []
    for case, slots, horizon, expected, provider in trials(engine):
        world = engine.build_v2_world(case, slots=slots, time_horizon=horizon,
                                      llm_fn=lambda *_: "{}", public_get=provider)
        q = engine.run_v2_quant_stage(world)
        actual = q["headline_formatted"] if q["metric"]["tier"] == "direct" else None
        total += 1
        expected_direct += expected is not None
        direct += actual is not None and expected is not None
        unsupported += actual is not None and expected is None
        invalid = []
        if actual != expected:
            invalid.append("value or tier")
        if expected and provider and q["used_anchor_ids"] != ["S9001"]:
            invalid.append("reference")
        if expected and not provider:
            lo, hi = (q.get("statistics") or {}).get("interval", [-1,-1])
            if not 0 <= lo <= float(expected.rstrip("%")) <= hi <= 100:
                invalid.append("interval")
        if invalid:
            failures.append(dict(case=case, expected=expected, actual=actual, invalid=invalid))
    print(json.dumps(dict(cases=total, passed=total-len(failures), eligible=expected_direct,
                          direct_on_eligible=direct, unsupported_direct=unsupported, failures=failures),
                     ensure_ascii=False, indent=2))
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
